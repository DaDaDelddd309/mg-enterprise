"""
MG 预置技能包 - 类似电脑管家的快捷功能
提供一键调用的实用功能
"""
import os
import logging
from typing import Dict, List, Any, Optional

logger = logging.getLogger("mg.skills")


# === 技能定义 ===

def skill_c_drive_analyze() -> str:
    """
    技能: 分析C盘空间使用情况
    
    一步到位,分析C盘:
    - 磁盘使用情况
    - 大文件夹TOP 10
    - 可清理项目
    - 预计可释放空间
    """
    from mg.tools.system_tools import analyze_system_disk
    return analyze_system_disk()


def skill_c_drive_quick_cleanup() -> str:
    """
    技能: C盘快速清理（模拟模式）
    
    分析可清理项目并模拟清理过程,不会实际删除文件
    """
    from mg.tools.system_tools import cleanup_c_drive
    return cleanup_c_drive(dry_run=True)


def skill_c_drive_real_cleanup() -> str:
    """
    技能: C盘实际清理
    
    ⚠️ 警告: 实际删除可清理文件
    只清理:
    - 系统临时文件
    - Windows更新缓存
    - 缩略图缓存
    - 浏览器缓存
    
    不会清理:
    - 回收站（需用户手动确认）
    - 任何用户文件
    """
    from mg.tools.system_tools import cleanup_c_drive
    return cleanup_c_drive(dry_run=False)


def skill_system_status() -> str:
    """
    技能: 获取系统状态概览
    
    显示:
    - 操作系统信息
    - CPU核心数
    - 内存使用
    - 所有磁盘使用情况
    """
    from mg.tools.system_tools import get_system_info
    return get_system_info()


def skill_system_health_check() -> str:
    """
    技能: 系统健康检查
    
    综合分析:
    - 磁盘空间（是否需要清理）
    - 内存使用（是否充足）
    - CPU状态
    - 给出优化建议
    """
    from mg.tools.system_tools import get_system_info, analyze_system_disk
    
    output = []
    output.append("=== 系统健康检查 ===\n")
    
    # 1. 系统信息
    sys_info = get_system_info()
    output.append(sys_info)
    output.append("")
    
    # 2. C盘分析
    disk_info = analyze_system_disk()
    output.append(disk_info)
    output.append("")
    
    # 3. 健康建议
    output.append("=== 健康建议 ===")
    
    # 解析C盘使用情况
    if "97.1%" in sys_info or "98%" in sys_info or "99%" in sys_info:
        output.append("⚠️ C盘空间严重不足,建议立即清理!")
        output.append("  建议执行: skill_c_drive_quick_cleanup 或 skill_c_drive_real_cleanup")
    elif "85%" in sys_info or "90%" in sys_info or "95%" in sys_info:
        output.append("⚠️ C盘空间偏紧,建议清理")
    else:
        output.append("✅ C盘空间充足")
    
    # 解析内存
    if "总内存: 1" in sys_info and "GB" in sys_info:
        if "可用内存: 0.5" in sys_info or "可用内存: 0.3" in sys_info:
            output.append("⚠️ 可用内存过低,建议关闭一些程序")
    elif "可用内存: 0.5" in sys_info or "可用内存: 0.3" in sys_info:
        output.append("⚠️ 可用内存过低,建议关闭一些程序")
    else:
        output.append("✅ 内存状态正常")
    
    return "\n".join(output)


def skill_full_cleanup_workflow() -> str:
    """
    技能: 完整清理流程（一站式）
    
    步骤:
    1. 分析C盘
    2. 显示可清理项
    3. 询问用户是否实际清理
    
    Returns:
        完整的清理报告和操作建议
    """
    output = []
    output.append("=== 一站式C盘清理 ===\n")
    
    # 1. 系统健康检查
    output.append("📊 步骤1: 系统健康检查")
    output.append("-" * 40)
    output.append(skill_system_health_check())
    output.append("")
    
    # 2. 清理建议
    output.append("💡 步骤2: 清理建议")
    output.append("-" * 40)
    output.append("推荐执行以下操作:")
    output.append("  1. 快速清理(模拟): skill_c_drive_quick_cleanup")
    output.append("  2. 实际清理(谨慎): skill_c_drive_real_cleanup")
    output.append("  3. 仅查看分析: skill_c_drive_analyze")
    
    return "\n".join(output)


# === 技能注册表 ===

SKILLS = {
    "skill_c_drive_analyze": {
        "function": skill_c_drive_analyze,
        "description": "分析C盘空间使用情况",
        "category": "system",
        "risk": "safe",  # safe / moderate / dangerous
        "tags": ["C盘", "磁盘", "分析", "空间"]
    },
    "skill_c_drive_quick_cleanup": {
        "function": skill_c_drive_quick_cleanup,
        "description": "C盘快速清理（模拟模式，不实际删除）",
        "category": "system",
        "risk": "safe",
        "tags": ["C盘", "清理", "模拟"]
    },
    "skill_c_drive_real_cleanup": {
        "function": skill_c_drive_real_cleanup,
        "description": "C盘实际清理（⚠️ 会删除临时文件）",
        "category": "system",
        "risk": "moderate",
        "tags": ["C盘", "清理", "实际"]
    },
    "skill_system_status": {
        "function": skill_system_status,
        "description": "获取系统状态概览",
        "category": "system",
        "risk": "safe",
        "tags": ["系统", "状态", "信息"]
    },
    "skill_system_health_check": {
        "function": skill_system_health_check,
        "description": "系统健康检查（综合分析）",
        "category": "system",
        "risk": "safe",
        "tags": ["系统", "健康", "检查"]
    },
    "skill_full_cleanup_workflow": {
        "function": skill_full_cleanup_workflow,
        "description": "一站式C盘清理流程",
        "category": "system",
        "risk": "safe",
        "tags": ["C盘", "清理", "流程"]
    },
}


def list_skills() -> List[str]:
    """列出所有可用技能"""
    return list(SKILLS.keys())


def get_skill(name: str) -> Optional[Dict]:
    """获取技能信息"""
    return SKILLS.get(name)


def call_skill(name: str) -> str:
    """调用技能"""
    skill = SKILLS.get(name)
    if not skill:
        return f"错误: 技能 {name} 不存在。可用技能: {', '.join(list_skills())}"
    
    try:
        logger.info(f"Calling skill: {name}")
        return skill["function"]()
    except Exception as e:
        logger.error(f"Skill {name} failed: {e}")
        return f"错误: 执行技能 {name} 失败 - {str(e)}"


def register_skills():
    """注册技能"""
    skill_names = list_skills()
    logger.info(f"Registered {len(skill_names)} skills: {', '.join(skill_names)}")


# 自动注册
register_skills()
