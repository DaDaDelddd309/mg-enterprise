"""
系统管理工具 - 类似电脑管家的功能
包括: C盘清理、磁盘分析、系统优化等
"""
import os
import shutil
import tempfile
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional

logger = logging.getLogger("mg.tools.system")


def register_tools(agent=None):
    """
    注册系统工具到MG工具系统
    
    支持两种调用方式:
    1. register_tools() - 无参，由 mg/tools/__init__.py 调用
    2. register_tools(agent) - 由 agent.py 调用，注册到agent的工具系统
    """
    from mg.tools import register_tool, _TOOL_REGISTRY
    from mg.agent import Tool
    
    # 定义所有系统工具
    tools = [
        ("analyze_system_disk", analyze_system_disk, "分析系统盘（C盘）空间使用情况"),
        ("cleanup_c_drive", cleanup_c_drive, "清理C盘空间（可模拟或实际删除）"),
        ("get_system_info", get_system_info, "获取系统信息（CPU/内存/磁盘）"),
    ]
    
    if agent is not None:
        # 由agent.py调用，注册到agent的ToolRegistry
        for name, func, desc in tools:
            try:
                # 使用Tool对象方式（与browser_navigate等保持一致）
                tool_spec = Tool(
                    name=name,
                    description=desc,
                    parameters={"type": "object", "properties": {}, "required": []},
                    function=func,
                    group="system"
                )
                agent.register_tool(tool_spec)
            except Exception as e:
                logger.warning(f"Failed to register tool {name} to agent: {e}")
        logger.info(f"System tools registered to agent ({len(tools)} tools)")
    else:
        # 由mg/tools/__init__.py调用，注册到全局注册表
        for name, func, desc in tools:
            register_tool(name=name, func=func, description=desc)
        logger.info(f"System tools registered to global registry ({len(tools)} tools)")


def _get_disk_usage(path: str = "C:\\") -> Dict[str, Any]:
    """
    获取磁盘使用情况
    
    Returns:
        {
            "total_gb": 100,
            "used_gb": 60,
            "free_gb": 40,
            "usage_percent": 60.0
        }
    """
    try:
        total, used, free = shutil.disk_usage(path)
        return {
            "total_gb": round(total / (1024**3), 2),
            "used_gb": round(used / (1024**3), 2),
            "free_gb": round(free / (1024**3), 2),
            "usage_percent": round(used / total * 100, 1)
        }
    except Exception as e:
        return {"error": str(e)}


def _analyze_c_drive() -> Dict[str, Any]:
    """
    分析C盘空间占用情况
    
    Returns:
        {
            "disk_usage": {...},
            "large_folders": [...],
            "cleanable_items": [...]
        }
    """
    c_drive = "C:\\"
    
    # 1. 磁盘使用情况
    disk_usage = _get_disk_usage(c_drive)
    
    # 2. 大文件夹分析（只扫描顶层目录，限制深度避免卡死）
    large_folders = []
    try:
        # 限制：要扫描的目录（避免扫描 Program Files 等大目录）
        scan_targets = ['Users', 'ProgramData', 'Windows']
        for item_name in scan_targets:
            item_path = os.path.join(c_drive, item_name)
            if os.path.exists(item_path):
                try:
                    # 只计算目录自己的大小 + 1层子目录（避免深度扫描）
                    size = _get_dir_size_limited(item_path, max_depth=2)
                    large_folders.append({
                        "path": item_path,
                        "size_mb": round(size / (1024**2), 2)
                    })
                except (PermissionError, FileNotFoundError):
                    pass
    except Exception as e:
        logger.warning(f"Failed to analyze C: drive folders: {e}")
    
    # 按大小排序
    large_folders.sort(key=lambda x: x["size_mb"], reverse=True)
    large_folders = large_folders[:10]  # 只取前10
    
    # 3. 可清理项目
    cleanable_items = _find_cleanable_items()
    
    return {
        "disk_usage": disk_usage,
        "large_folders": large_folders,
        "cleanable_items": cleanable_items
    }


def _get_dir_size_limited(path: str, max_depth: int = 3) -> int:
    """限制深度的目录大小计算（避免深度扫描卡死）"""
    total = 0
    
    def _scan(current_path: str, depth: int):
        nonlocal total
        if depth > max_depth:
            return
        try:
            for entry in os.scandir(current_path):
                try:
                    if entry.is_file(follow_symlinks=False):
                        total += entry.stat().st_size
                    elif entry.is_dir(follow_symlinks=False):
                        _scan(entry.path, depth + 1)
                except (PermissionError, FileNotFoundError):
                    continue
        except (PermissionError, FileNotFoundError):
            pass
    
    _scan(path, 0)
    return total


def _find_cleanable_items() -> List[Dict[str, Any]]:
    """
    查找可清理的项目
    
    Returns:
        [
            {
                "name": "临时文件",
                "path": "C:\\Users\\...\\AppData\\Local\\Temp",
                "size_mb": 500.0,
                "safe_to_delete": True,
                "description": "系统临时文件，可以安全删除"
            },
            ...
        ]
    """
    cleanable = []
    
    # 1. 系统临时文件（去重）
    temp_paths = [
        os.environ.get('TEMP', 'C:\\Windows\\Temp'),
        os.environ.get('TMP', 'C:\\Windows\\Temp'),
        'C:\\Windows\\Temp',
    ]
    # 去重
    temp_paths = list(dict.fromkeys(temp_paths))  # 保留顺序去重
    for temp_path in temp_paths:
        if os.path.exists(temp_path):
            size = _get_dir_size(temp_path)
            if size > 0:
                cleanable.append({
                    "name": "系统临时文件",
                    "path": temp_path,
                    "size_mb": round(size / (1024**2), 2),
                    "safe_to_delete": True,
                    "description": "系统和应用程序的临时文件，可以安全删除"
                })
    
    # 2. 回收站
    recycler_path = 'C:\\$Recycle.Bin'
    if os.path.exists(recycler_path):
        size = _get_dir_size(recycler_path)
        if size > 0:
            cleanable.append({
                "name": "回收站",
                "path": recycler_path,
                "size_mb": round(size / (1024**2), 2),
                "safe_to_delete": True,
                "description": "已删除的文件，清空回收站可以释放空间"
            })
    
    # 3. Windows更新缓存
    updates_path = 'C:\\Windows\\SoftwareDistribution\\Download'
    if os.path.exists(updates_path):
        size = _get_dir_size(updates_path)
        if size > 0:
            cleanable.append({
                "name": "Windows更新缓存",
                "path": updates_path,
                "size_mb": round(size / (1024**2), 2),
                "safe_to_delete": True,
                "description": "Windows更新下载的缓存文件，可以安全删除"
            })
    
    # 4. 浏览器缓存（常见路径）
    browser_caches = [
        os.path.expandvars(r'%LOCALAPPDATA%\Google\Chrome\User Data\Default\Cache'),
        os.path.expandvars(r'%LOCALAPPDATA%\Microsoft\Edge\User Data\Default\Cache'),
    ]
    for cache_path in browser_caches:
        if os.path.exists(cache_path):
            size = _get_dir_size(cache_path)
            if size > 0:
                cleanable.append({
                    "name": "浏览器缓存",
                    "path": cache_path,
                    "size_mb": round(size / (1024**2), 2),
                    "safe_to_delete": True,
                    "description": "浏览器缓存文件，删除后首次访问网站会稍慢"
                })
    
    # 5. 缩略图缓存
    thumbnails_path = os.path.expandvars(r'%LOCALAPPDATA%\Microsoft\Windows\Explorer')
    if os.path.exists(thumbnails_path):
        size = _get_dir_size(thumbnails_path)
        if size > 0:
            cleanable.append({
                "name": "缩略图缓存",
                "path": thumbnails_path,
                "size_mb": round(size / (1024**2), 2),
                "safe_to_delete": True,
                "description": "文件夹缩略图缓存，删除后系统会重新生成"
            })
    
    return cleanable


def _get_dir_size(path: str) -> int:
    """计算目录大小（字节）"""
    total = 0
    try:
        for entry in os.scandir(path):
            if entry.is_file():
                total += entry.stat().st_size
            elif entry.is_dir():
                total += _get_dir_size(entry.path)
    except (PermissionError, FileNotFoundError):
        pass
    return total


def _cleanup_disk(cleanup_plan: List[Dict], dry_run: bool = True) -> Dict[str, Any]:
    """
    执行磁盘清理
    
    Args:
        cleanup_plan: 清理计划列表，每个元素包含 {name, path, size_mb}
        dry_run: 如果是True，只模拟清理，不实际删除
    
    Returns:
        {
            "success": True,
            "cleaned_mb": 500.0,
            "details": [...],
            "errors": [...]
        }
    """
    total_cleaned = 0
    details = []
    errors = []
    
    for item in cleanup_plan:
        path = item["path"]
        name = item["name"]
        
        if not os.path.exists(path):
            errors.append(f"{name}: 路径不存在 {path}")
            continue
        
        if dry_run:
            # 模拟模式：只记录
            details.append({
                "name": name,
                "path": path,
                "size_mb": item["size_mb"],
                "status": "模拟清理（未实际删除）"
            })
            total_cleaned += item["size_mb"]
        else:
            # 实际清理
            try:
                cleaned_size = 0
                if os.path.isfile(path):
                    cleaned_size = os.path.getsize(path)
                    os.remove(path)
                elif os.path.isdir(path):
                    cleaned_size = _get_dir_size(path)
                    shutil.rmtree(path, ignore_errors=True)
                
                details.append({
                    "name": name,
                    "path": path,
                    "size_mb": round(cleaned_size / (1024**2), 2),
                    "status": "已清理"
                })
                total_cleaned += cleaned_size / (1024**2)
            except Exception as e:
                errors.append(f"{name}: 清理失败 - {str(e)}")
    
    return {
        "success": len(errors) == 0,
        "cleaned_mb": round(total_cleaned, 2),
        "details": details,
        "errors": errors
    }


# === 对外接口函数 ===

def analyze_system_disk() -> str:
    """
    分析系统盘（C盘）空间使用情况
    
    MG工具接口
    """
    try:
        analysis = _analyze_c_drive()
        
        # 格式化输出
        output = []
        output.append("=== C盘空间分析 ===\n")
        
        # 1. 磁盘使用情况
        usage = analysis["disk_usage"]
        output.append(f"【磁盘使用情况】")
        output.append(f"  总容量: {usage['total_gb']} GB")
        output.append(f"  已使用: {usage['used_gb']} GB ({usage['usage_percent']}%)")
        output.append(f"  剩余空间: {usage['free_gb']} GB\n")
        
        # 2. 大文件夹
        output.append("【大文件夹 TOP 10】")
        for i, folder in enumerate(analysis["large_folders"], 1):
            output.append(f"  {i}. {folder['path']} - {folder['size_mb']} MB")
        output.append("")
        
        # 3. 可清理项目
        output.append("【可清理项目】")
        total_cleanable = 0
        for i, item in enumerate(analysis["cleanable_items"], 1):
            output.append(f"  {i}. {item['name']} - {item['size_mb']} MB")
            output.append(f"     路径: {item['path']}")
            output.append(f"     说明: {item['description']}")
            total_cleanable += item['size_mb']
        output.append(f"\n【可释放空间总计】约 {round(total_cleanable, 2)} MB ({round(total_cleanable/1024, 2)} GB)")
        
        return "\n".join(output)
    except Exception as e:
        return f"错误: 分析C盘失败 - {str(e)}"


def cleanup_c_drive(dry_run: bool = True) -> str:
    """
    清理C盘空间
    
    Args:
        dry_run: 如果为True，只模拟清理；如果为False，实际删除文件
    
    MG工具接口
    """
    try:
        # 1. 分析可清理项目
        analysis = _analyze_c_drive()
        cleanable_items = analysis["cleanable_items"]
        
        if not cleanable_items:
            return "未找到可清理的项目"
        
        # 2. 执行清理
        cleanup_plan = [{"name": item["name"], "path": item["path"], "size_mb": item["size_mb"]} 
                       for item in cleanable_items]
        
        result = _cleanup_disk(cleanup_plan, dry_run=dry_run)
        
        # 3. 格式化输出
        output = []
        if dry_run:
            output.append("=== C盘清理模拟（未实际删除）===\n")
        else:
            output.append("=== C盘清理完成 ===\n")
        
        output.append(f"清理项目数: {len(cleanup_plan)}")
        output.append(f"释放空间: {result['cleaned_mb']} MB ({round(result['cleaned_mb']/1024, 2)} GB)\n")
        
        output.append("【清理详情】")
        for detail in result["details"]:
            output.append(f"  ✓ {detail['name']} - {detail['size_mb']} MB")
            output.append(f"    状态: {detail['status']}")
        
        if result["errors"]:
            output.append("\n【错误】")
            for error in result["errors"]:
                output.append(f"  ✗ {error}")
        
        return "\n".join(output)
    except Exception as e:
        return f"错误: 清理C盘失败 - {str(e)}"


def get_system_info() -> str:
    """
    获取系统信息
    
    MG工具接口
    """
    import platform
    import subprocess
    
    try:
        info = []
        info.append("=== 系统信息 ===\n")
        
        # 系统信息
        info.append(f"操作系统: {platform.system()} {platform.release()}")
        info.append(f"版本: {platform.version()}")
        info.append(f"架构: {platform.machine()}\n")
        
        # CPU信息
        info.append(f"CPU: {platform.processor()}")
        info.append(f"核心数: {os.cpu_count()} (逻辑)\n")
        
        # 内存信息（Windows使用wmic）
        if platform.system() == "Windows":
            try:
                result = subprocess.run(
                    ["wmic", "OS", "get", "TotalVisibleMemorySize,FreePhysicalMemory", "/VALUE"],
                    capture_output=True, text=True, timeout=5
                )
                for line in result.stdout.split("\n"):
                    if "TotalVisibleMemorySize" in line:
                        total_kb = int(line.split("=")[1].strip())
                        info.append(f"总内存: {round(total_kb / (1024**2), 2)} GB")
                    elif "FreePhysicalMemory" in line:
                        free_kb = int(line.split("=")[1].strip())
                        info.append(f"可用内存: {round(free_kb / (1024**2), 2)} GB")
            except Exception:
                info.append("内存信息: 获取失败（需要管理员权限）")
        else:
            try:
                with open('/proc/meminfo', 'r') as f:
                    for line in f:
                        if 'MemTotal' in line:
                            total_kb = int(line.split()[1])
                            info.append(f"总内存: {round(total_kb / (1024**2), 2)} GB")
                        elif 'MemAvailable' in line:
                            avail_kb = int(line.split()[1])
                            info.append(f"可用内存: {round(avail_kb / (1024**2), 2)} GB")
                            break
            except Exception:
                info.append("内存信息: 获取失败")
        
        info.append("")
        
        # 磁盘信息
        info.append("【磁盘信息】")
        if platform.system() == "Windows":
            # Windows: 列出所有驱动器
            drives = ['C:', 'D:', 'E:', 'F:', 'G:']
            for drive in drives:
                if os.path.exists(drive):
                    try:
                        total, used, free = shutil.disk_usage(drive)
                        info.append(f"  {drive}\\")
                        info.append(f"    总容量: {round(total / (1024**3), 2)} GB")
                        info.append(f"    已使用: {round(used / (1024**3), 2)} GB ({round(used/total*100, 1)}%)")
                        info.append(f"    剩余: {round(free / (1024**3), 2)} GB")
                    except Exception:
                        pass
        else:
            # Linux/Mac
            try:
                total, used, free = shutil.disk_usage("/")
                info.append(f"  /")
                info.append(f"    总容量: {round(total / (1024**3), 2)} GB")
                info.append(f"    已使用: {round(used / (1024**3), 2)} GB ({round(used/total*100, 1)}%)")
                info.append(f"    剩余: {round(free / (1024**3), 2)} GB")
            except Exception:
                pass
        
        return "\n".join(info)
    except Exception as e:
        return f"错误: 获取系统信息失败 - {str(e)}"
