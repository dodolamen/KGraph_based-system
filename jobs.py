import json
import os
import shutil
import subprocess
import threading
import time
import uuid
import atexit
import sys
from typing import Dict, Any, List, Optional

# 强制加载环境变量
from dotenv import load_dotenv
load_dotenv()

# ========== 路径配置 ==========
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JOBS_PATH = os.path.join(BASE_DIR, "jobs.json")
RUNS_DIR = os.path.join(BASE_DIR, "job_runs")

# 确保目录存在
os.makedirs(RUNS_DIR, exist_ok=True)
if os.path.dirname(JOBS_PATH):
    os.makedirs(os.path.dirname(JOBS_PATH), exist_ok=True)

# ========== LAMMPS 配置 ==========
_LAMMPS_EXE_RAW = (os.getenv("LAMMPS_EXE") or os.getenv("LAMMPS_EXEC") or "").strip()
LAMMPS_EXE = _LAMMPS_EXE_RAW.strip('"').strip("'")
LAMMPS_NP = os.getenv("LAMMPS_NP")

# ========== 全局变量 ==========
jobs: Dict[str, Dict[str, Any]] = {}
_LOCK = threading.Lock()
_running_processes = set()
_process_lock = threading.Lock()

# ========== 调试输出 ==========
def _debug_print(msg: str) -> None:
    print(f"[jobs.py] {msg}", file=sys.stderr, flush=True)

_debug_print(f"JOBS_PATH = {JOBS_PATH}")
_debug_print(f"RUNS_DIR = {RUNS_DIR}")
_debug_print(f"LAMMPS_EXE = {LAMMPS_EXE if LAMMPS_EXE else '未设置'}")

# ========== 材料属性 ==========
MATERIAL_PROPS = {
    "Al": {"mass": 26.9815, "lattice": 4.05},
    "Cu": {"mass": 63.546,  "lattice": 3.61},
    "Fe": {"mass": 55.845,  "lattice": 2.87},
    "Si": {"mass": 28.085,  "lattice": 5.43},
    "Ar": {"mass": 39.948,  "lattice": 5.26},
}

# ========== 文件操作 ==========
def load_jobs() -> None:
    global jobs
    with _LOCK:
        if not os.path.isfile(JOBS_PATH):
            jobs = {}
            _debug_print("jobs.json 不存在，初始化为空字典")
            return
        try:
            with open(JOBS_PATH, "r", encoding="utf-8") as f:
                content = f.read().strip()  # 先读内容，过滤空白
                if not content:  # 文件是空的 → 直接当空字典
                    jobs = {}
                    _debug_print("jobs.json 为空文件，已重置")
                    return
                data = json.loads(content)
            jobs = data if isinstance(data, dict) else {}
            _debug_print(f"已加载 {len(jobs)} 个历史任务")
        except Exception as e:
            _debug_print(f"加载 jobs.json 失败: {e}")
            jobs = {}  # 出错直接用空字典，不卡住
            # 自动修复：保存一个合法的空文件
            try:
                with open(JOBS_PATH, "w", encoding="utf-8") as f:
                    json.dump({}, f, ensure_ascii=False, indent=2)
                _debug_print("已自动修复损坏的 jobs.json")
            except:
                pass
def save_jobs() -> None:
    _debug_print(f"save_jobs 开始执行，JOBS_PATH = {JOBS_PATH}")
    try:
        # 不加锁，直接快速写入，避免死锁
        with open(JOBS_PATH, "w", encoding="utf-8") as f:
            json.dump(jobs, f, ensure_ascii=False, indent=2)
        _debug_print("jobs.json 保存成功")
    except Exception as e:
        _debug_print(f"保存 jobs.json 失败: {e}")
# ========== 子进程清理 ==========
def _cleanup_processes() -> None:
    with _process_lock:
        procs = list(_running_processes)
        _running_processes.clear()
    for proc in procs:
        try:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=3)
        except:
            try:
                proc.kill()
            except:
                pass

atexit.register(_cleanup_processes)

# ========== LAMMPS 路径解析 ==========
def _resolve_lammps_exe() -> Optional[str]:
    if LAMMPS_EXE:
        # 处理可能存在的引号
        exe_path = LAMMPS_EXE.strip('"').strip("'")
        if os.path.isfile(exe_path):
            return os.path.abspath(exe_path)
        w = shutil.which(exe_path)
        if w:
            return w
        _debug_print(f"环境变量指定的 LAMMPS_EXE 无效: {LAMMPS_EXE}")
    # 搜索常见名称
    for cand in ["lmp", "lmp_serial", "lmp_mpi", "lammps", "lammps.exe", "lmp.exe"]:
        w = shutil.which(cand)
        if w:
            _debug_print(f"在 PATH 中找到 LAMMPS: {w}")
            return w
    _debug_print("未找到任何 LAMMPS 可执行文件")
    return None

def _job_dir(job_id: str) -> str:
    return os.path.join(RUNS_DIR, job_id)

# ========== 势文件处理 ==========
def _candidate_potential_dirs(lammps_exe: str) -> List[str]:
    extra = (os.getenv("LAMMPS_POTENTIALS_DIR") or os.getenv("LAMMPS_POTENTIALS") or "").strip().strip('"').strip("'")
    dirs: List[str] = []
    if extra and os.path.isdir(extra):
        dirs.append(extra)
    exe_dir = os.path.dirname(os.path.abspath(lammps_exe))
    root = os.path.dirname(exe_dir)
    candidates = [
        os.path.join(root, "potentials"),
        os.path.join(root, "Potentials"),
        os.path.join(root, "share", "lammps", "potentials"),
        os.path.join(root, "tools", "potentials"),
        os.path.join(root, "..", "Potentials"),
    ]
    for cand in candidates:
        abs_cand = os.path.abspath(cand)
        if os.path.isdir(abs_cand) and abs_cand not in dirs:
            dirs.append(abs_cand)
    return dirs

def _find_potential_file(filename: str, lammps_exe: str) -> Optional[str]:
    fn = (filename or "").strip().strip('"').strip("'")
    if not fn:
        return None
    if os.path.isabs(fn) and os.path.isfile(fn):
        return fn
    for d in _candidate_potential_dirs(lammps_exe):
        cand = os.path.join(d, fn)
        if os.path.isfile(cand):
            return cand
    return None

def _rewrite_pair_coeff_and_stage_potentials(lines: List[str], *, lammps_exe: str, run_dir: str, job_id: str) -> List[str]:
    out: List[str] = []
    for ln in lines:
        s = ln.strip()
        low = s.lower()
        if low.startswith("pair_coeff") and "* *" in low:
            parts = s.split()
            if len(parts) >= 4 and parts[1] == "*" and parts[2] == "*":
                raw_file = parts[3]
                stripped = raw_file.strip('"').strip("'")
                local_path = os.path.join(run_dir, stripped)
                if (not os.path.isabs(stripped)) and (not os.path.isfile(local_path)):
                    found = _find_potential_file(stripped, lammps_exe)
                    if found:
                        try:
                            shutil.copy2(found, local_path)
                            _append_log(job_id, f"[potentials] 已复制势文件到任务目录: {stripped}\n")
                        except Exception as e:
                            _append_log(job_id, f"[potentials] 复制势文件失败: {found} -> {local_path} ({e})\n")
                    else:
                        _append_log(job_id, f"[potentials] 未找到势文件: {stripped}（模拟可能因缺少势文件而失败）\n")
                # 如果文件名包含空格，加上引号
                if ' ' in stripped or '\t' in stripped:
                    parts[3] = f'"{stripped}"'
                    ln = " ".join(parts)
        out.append(ln)
    return out

# ========== 日志与状态更新 ==========
def _append_log(job_id: str, text: str, max_chars: int = 20000) -> None:
    job = jobs.get(job_id)
    if not job:
        return
    cur = str(job.get("log") or "")
    cur = (cur + text) if text else cur
    if len(cur) > max_chars:
        cur = cur[-max_chars:]
    job["log"] = cur
    save_jobs()

def update_job(
    job_id: str,
    *,
    status: Optional[str] = None,
    log: Optional[str] = None,
    energy: Optional[List] = None,
) -> None:
    job = jobs.get(job_id)
    if not job:
        return
    with _LOCK:
        if status is not None:
            job["status"] = status
            _debug_print(f"任务 {job_id} 状态更新为 {status}")
        if log is not None:
            job["log"] = log
        if energy is not None:
            job["energy"] = energy
        save_jobs()

# ========== 后台运行任务 ==========
def _run_lammps_job(job_id: str) -> None:
    _debug_print(f"========== 后台线程启动，任务ID: {job_id} ==========")
    job = jobs.get(job_id)
    if not job:
        _debug_print(f"任务 {job_id} 不在内存中")
        return

    update_job(job_id, status="preparing", log="正在准备运行环境...\n")

    try:
        exe = _resolve_lammps_exe()
        _debug_print(f"解析 LAMMPS 可执行文件: {exe}")
        if not exe:
            update_job(job_id, status="failed", log="未找到 LAMMPS 可执行文件。请设置环境变量 LAMMPS_EXE。")
            return

        run_dir = _job_dir(job_id)
        os.makedirs(run_dir, exist_ok=True)
        _debug_print(f"工作目录: {run_dir}")

        cmds = str(job.get("commands") or "").strip()
        if not cmds:
            update_job(job_id, status="failed", log="commands 为空，无法运行。")
            return

        lines = [ln.rstrip() for ln in cmds.splitlines()]
        low_lines = [ln.strip().lower() for ln in lines if ln.strip()]
        has_units = any(ln.startswith("units ") for ln in low_lines)
        has_atom_style = any(ln.startswith("atom_style ") for ln in low_lines)
        has_box = any(ln.startswith("read_data") or ln.startswith("create_box") for ln in low_lines)
        has_log = any(ln.strip().lower().startswith("log ") for ln in lines)
        has_echo = any(ln.strip().lower().startswith("echo ") for ln in lines)

        material = str(job.get("material") or "").strip() or "Al"
        props = MATERIAL_PROPS.get(material, MATERIAL_PROPS["Al"])

        scaffold = []
        if not has_units:
            scaffold.append("units metal")
        if not has_atom_style:
            scaffold.append("atom_style atomic")
        scaffold.append("boundary p p p")
        if not has_box:
            a = props["lattice"]
            scaffold.extend([
                f"lattice fcc {a}",
                "region box block 0 6 0 6 0 6",
                "create_box 1 box",
                "create_atoms 1 box",
                f"mass 1 {props['mass']}",
            ])

        header = []
        if not has_log:
            header.append("log log.lammps")
        if not has_echo:
            header.append("echo both")

        lines = _rewrite_pair_coeff_and_stage_potentials(lines, lammps_exe=exe, run_dir=run_dir, job_id=job_id)
        script = "\n".join(header + scaffold + lines).strip() + "\n"
        in_path = os.path.join(run_dir, "in.lammps")
        with open(in_path, "w", encoding="utf-8") as f:
            f.write(script)
        _debug_print(f"输入脚本已写入: {in_path}")

        if LAMMPS_NP and LAMMPS_NP.isdigit():
            mpiexec = shutil.which("mpiexec") or shutil.which("mpirun")
            if mpiexec:
                cmd = [mpiexec, "-np", LAMMPS_NP, exe, "-in", "in.lammps"]
            else:
                cmd = [exe, "-in", "in.lammps"]
                _append_log(job_id, "警告：设置了 LAMMPS_NP 但未找到 mpiexec，将使用单进程运行。\n")
        else:
            cmd = [exe, "-in", "in.lammps"]

        update_job(job_id, status="running", log=f"启动 LAMMPS: {' '.join(cmd)}\n工作目录: {run_dir}\n")
        _debug_print(f"任务 {job_id} 启动进程: {cmd}")

        TIMEOUT_SECONDS = 1800
        proc = None
        try:
            # [fire] 修复 Windows GBK 编码错误
            proc = subprocess.Popen(
                cmd,
                cwd=run_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                encoding="utf-8",
                errors="replace"  # 关键修复
            )
            with _process_lock:
                _running_processes.add(proc)

            last_flush = time.time()
            start_time = time.time()
            buf = []

            while True:
                if time.time() - start_time > TIMEOUT_SECONDS:
                    proc.terminate()
                    time.sleep(2)
                    if proc.poll() is None:
                        proc.kill()
                    _append_log(job_id, f"\n⏱ 任务超时，强制终止\n")
                    update_job(job_id, status="failed")
                    return

                line = proc.stdout.readline()
                if line:
                    buf.append(line)

                if time.time() - last_flush >= 0.5:
                    if buf:
                        _append_log(job_id, "".join(buf))
                        buf.clear()
                    last_flush = time.time()

                if proc.poll() is not None:
                    break

            if buf:
                _append_log(job_id, "".join(buf))

        except Exception as e:
            _append_log(job_id, f"\n[错误] {e}\n")
        finally:
            if proc:
                with _process_lock:
                    _running_processes.discard(proc)
                if proc.poll() is None:
                    proc.terminate()
                    time.sleep(2)
                    if proc.poll() is None:
                        proc.kill()
                rc = proc.wait()

        if rc == 0:
            _append_log(job_id, "\n[OK] LAMMPS 运行完成（exit_code=0）\n")
            update_job(job_id, status="done")
        else:
            _append_log(job_id, f"\n[X] LAMMPS 运行失败（exit_code={rc}）\n")
            update_job(job_id, status="failed")

    except Exception as e:
        _debug_print(f"任务 {job_id} 顶层异常: {e}")
        update_job(job_id, status="failed", log=f"任务启动异常: {e}")
def submit_job(material: str, potential: str, commands: str) -> str:
    _debug_print("submit_job 被调用")
    _debug_print(f"当前工作目录: {os.getcwd()}")
    _debug_print(f"JOBS_PATH 绝对路径: {os.path.abspath(JOBS_PATH)}")
    #load_jobs()  # 加载历史任务（确保 jobs 字典包含旧数据）

    jid = str(uuid.uuid4())
    job = {
        "id": jid,
        "material": material,
        "potential": potential,
        "commands": commands,
        "status": "pending",
        "log": "任务已提交，等待启动...\n",
        "energy": [],
    }
    with _LOCK:
        jobs[jid] = job
        save_jobs()
    _debug_print(f"任务 {jid} 已保存到 {JOBS_PATH}，准备启动后台线程")
    thread = threading.Thread(target=_run_lammps_job, args=(jid,), daemon=True)
    thread.start()
    _debug_print(f"后台线程已启动，任务ID: {jid}")
    return jid

# 启动时加载历史任务
load_jobs()