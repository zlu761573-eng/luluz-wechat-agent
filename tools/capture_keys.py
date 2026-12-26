"""lldb 脚本：目标进程启动时记录 CommonCrypto `CCKeyDerivationPBKDF` 的调用参数（主密钥、盐、轮数、PRF）。

只读取寄存器和参数指向的内存，不修改目标进程；收工后 detach，目标进程继续正常运行。
作用等同 vchat 自带的 `vchat key`（frida 方案）——官方签名的微信不允许 frida 附加，
所以改用系统调试器这条通道；密钥的 derivation / 校验仍由 vchat 自己的代码完成。

两种用法：
  run()           调试器自己启动目标进程（目标不受保护时可用）
  run_attached()  已通过 gdb-remote 连上 debugserver，等它 attach 到目标后下断点（用于受保护的进程）
"""
import json
import os
import time

import lldb

OUT = os.path.expanduser("~/.vchat/setup/capture.jsonl")
STATE = os.path.expanduser("~/.vchat/setup/capture.state")
SYMBOL = "CCKeyDerivationPBKDF"
MAX_SECONDS = 420      # 下断点后最多盯这么久（含你在微信里登录的时间）
QUIET_SECONDS = 45     # 收到第一条记录后，再安静这么久就收工
WAIT_SECONDS = 180     # run_attached：等目标进程被 attach 的最长时间

_records = []
_last = 0.0
_started = 0.0


def _state(**kw):
    kw["records"] = len(_records)
    with open(STATE, "w") as f:
        json.dump(kw, f)


def _hex(process, addr, length):
    if not addr or length <= 0 or length > 4096:
        return None
    err = lldb.SBError()
    data = process.ReadMemory(addr, length, err)
    if not err.Success() or data is None:
        return None
    return bytes(data).hex()


def on_bp(frame, bp_loc, internal_dict):
    """断点回调：返回 False 表示不停下，让目标继续运行。"""
    global _last
    try:
        process = frame.GetThread().GetProcess()

        def reg(name):
            return frame.FindRegister(name).GetValueAsUnsigned()

        algo = reg("x0") & 0xFFFFFFFF
        rounds = reg("x6") & 0xFFFFFFFF
        if algo != 2 or rounds <= 1000:      # 只关心 kCCPBKDF2
            return False
        rec = {"t": time.time(), "pwd": _hex(process, reg("x1"), reg("x2")),
               "salt": _hex(process, reg("x3"), reg("x4")),
               "rounds": rounds, "prf": reg("x5") & 0xFFFFFFFF}
        if rec["pwd"] and rec["salt"]:
            _records.append(rec)
            _last = time.time()
            with open(OUT, "a") as f:
                f.write(json.dumps(rec) + "\n")
            print("[capture] #%d  prf=%d rounds=%d pwd=%dB salt=%dB" % (
                len(_records), rec["prf"], rounds,
                len(rec["pwd"]) // 2, len(rec["salt"]) // 2), flush=True)
    except Exception as e:  # noqa: BLE001
        print("[capture] callback error: %s" % e, flush=True)
    return False


def _env():
    global OUT, STATE, QUIET_SECONDS, MAX_SECONDS, WAIT_SECONDS
    OUT = os.environ.get("CAPTURE_OUT", OUT)
    STATE = os.environ.get("CAPTURE_STATE", STATE)
    QUIET_SECONDS = float(os.environ.get("CAPTURE_QUIET", QUIET_SECONDS))
    MAX_SECONDS = float(os.environ.get("CAPTURE_MAX", MAX_SECONDS))
    WAIT_SECONDS = float(os.environ.get("CAPTURE_WAIT", WAIT_SECONDS))


def _state_name(state):
    names = {"running": lldb.eStateRunning, "stopped": lldb.eStateStopped, "exited": lldb.eStateExited,
             "detached": lldb.eStateDetached, "invalid": lldb.eStateInvalid}
    for name, value in names.items():
        if state == value:
            return name
    return str(state)


def _supervise(process):
    """让进程继续跑；收工（安静够久 / 超时 / 进程结束）后 detach。"""
    global _started
    _started = time.time()
    err = process.Continue()
    if not err.Success():
        print("[capture] 恢复运行失败: %s" % err.GetCString(), flush=True)
    time.sleep(1.5)
    print("[capture] 当前状态: %s" % _state_name(process.GetState()), flush=True)
    while True:
        time.sleep(1)
        state = process.GetState()
        if state in (lldb.eStateExited, lldb.eStateDetached, lldb.eStateInvalid):
            _state(status="process-ended", state=state)
            print("[capture] 目标进程已结束（state=%d）" % state, flush=True)
            return
        if state == lldb.eStateStopped:
            print("[capture] 停下: %s → 继续" % process.GetSelectedThread().GetStopDescription(200), flush=True)
            process.Continue()
        now = time.time()
        if _records and now - _last >= QUIET_SECONDS:
            break
        if now - _started >= MAX_SECONDS:
            break
    d = process.Detach()
    _state(status="done", detached=bool(d.Success()))
    print("[capture] 收到 %d 条记录，已脱离调试器（%s），目标进程继续运行。" % (
        len(_records), "ok" if d.Success() else d.GetCString()), flush=True)


def _set_bp_and_go(process):
    bp = process.GetTarget().BreakpointCreateByName(SYMBOL)
    bp.SetScriptCallbackFunction("capture_keys.on_bp")
    print("[capture] 目标进程 pid=%d 已停住，断点位置=%d 个。现在可以正常使用/登录它。" % (
        process.GetProcessID(), bp.GetNumLocations()), flush=True)
    _state(status="running", pid=process.GetProcessID(), bp=bp.GetNumLocations())
    _supervise(process)


def run():
    _env()
    dbg = lldb.debugger
    dbg.SetAsync(True)
    target = dbg.GetSelectedTarget()
    li = lldb.SBLaunchInfo(None)
    args = json.loads(os.environ.get("CAPTURE_ARGS", "null"))
    if args:
        li.SetArguments(args, False)
    li.SetLaunchFlags(lldb.eLaunchFlagStopAtEntry)
    err = lldb.SBError()
    _state(status="launching")
    process = target.Launch(li, err)
    if not err.Success() or not process or not process.IsValid():
        _state(status="launch-failed", error=err.GetCString())
        print("[capture] 启动失败: %s" % err.GetCString(), flush=True)
        return
    print("[capture] 已启动 pid=%d。" % process.GetProcessID(), flush=True)
    _set_bp_and_go(process)


def run_attached():
    _env()
    dbg = lldb.debugger
    dbg.SetAsync(True)
    target = dbg.GetSelectedTarget()
    _state(status="waiting-for-process")
    print("[capture] 已连上调试服务，等待目标进程启动（最多 %d 秒）…" % int(WAIT_SECONDS), flush=True)
    deadline = time.time() + WAIT_SECONDS
    while time.time() < deadline:
        process = target.GetProcess()
        if process and process.IsValid() and process.GetState() == lldb.eStateStopped:
            _set_bp_and_go(process)
            return
        time.sleep(0.5)
    _state(status="no-process")
    print("[capture] %d 秒内没有等到目标进程。" % int(WAIT_SECONDS), flush=True)
