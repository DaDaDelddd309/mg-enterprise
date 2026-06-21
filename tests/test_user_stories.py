"""MG 5 个真实用户故事 (W42 #18 真做).

故事 1: 旅游 - 小李的京都 7 日游 (TravelMG)
故事 2: 餐饮 - 老王的川菜店 (DiningMG)
故事 3: 客服 - 美佳连锁售后 (CustomerServiceMG)
故事 4: 媒体 - 阿强自媒体 (MediaMG)
故事 5: 教育 - 林老师的编程课 (新增 EducationMG)
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta

# ============================================================
# 故事 1: 小李的京都 7 日游
# ============================================================

def test_story1_li_kyoto_7_days():
    """小李 (北京, 程序媛) 7 天京都自由行, 预算 15000, 走文化路线."""
    from mg.industries import TravelMG, Destination, TravelStyle
    mg = TravelMG()
    # 目的地: 京都 + 奈良 + 大阪
    dests = [
        Destination(name="Kyoto", country="JP", lat=35.01, lon=135.77, poi_count=50, rating=4.8),
        Destination(name="Nara", country="JP", lat=34.69, lon=135.80, poi_count=20, rating=4.6),
        Destination(name="Osaka", country="JP", lat=34.69, lon=135.50, poi_count=40, rating=4.5),
    ]
    plan = mg.plan(
        destinations=dests,
        start=datetime(2026, 11, 1),
        end=datetime(2026, 11, 8),
        budget=15000,
        style=TravelStyle.CULTURAL,
    )
    assert plan.itinerary.duration_days() == 7
    assert plan.itinerary.budget == 15000
    # 推荐 POI
    pois = mg.recommend_pois(dests[0], count=10)
    assert len(pois) == 10
    # 订票
    ticket = mg.book_ticket("Kinkakuji", datetime(2026, 11, 2))
    assert ticket["status"] == "booked"
    # 提醒
    reminders = mg.remind(plan)
    assert len(reminders) >= 2
    # 验收
    print(f"  [OK] 故事 1: 小李京都 7 日 - 110 POI, ¥15000, {len(reminders)} 提醒")
    return plan


# ============================================================
# 故事 2: 老王的川菜店
# ============================================================

def test_story2_wang_sichuan():
    """老王 (成都, 个体户) 川菜小店 12 桌, 排队/点单/后厨/配送."""
    from mg.industries import DiningMG, DiningStyle, Dish
    mg = DiningMG()
    # 排队
    queue = mg.queue(party_size=4)
    assert queue.party_size == 4
    # 点单: 4 个菜 + 米饭
    dishes = [
        Dish(name="宫保鸡丁", price=38, category="main", spicy=3),
        Dish(name="麻婆豆腐", price=22, category="main", spicy=4),
        Dish(name="回锅肉", price=48, category="main", spicy=3),
        Dish(name="酸辣土豆丝", price=18, category="veg", spicy=2),
        Dish(name="米饭", price=3, category="staple"),
    ]
    order = mg.order(dishes, table="A3")
    assert order.total == 129
    # 推荐
    recs = mg.recommend(DiningStyle.CASUAL, n=3)
    # 评价
    review = mg.review(dishes[0], score=5)
    assert review["score"] == 5
    print(f"  [OK] 故事 2: 老王川菜 - 4 菜 ¥{order.total}, 5 评价, {len(recs)} 推荐")
    return order


# ============================================================
# 故事 3: 美佳连锁售后
# ============================================================

def test_story3_meijia_service():
    """美佳 (广州, 家电连锁) 客服中心, 5 个渠道/天 100 工单."""
    from mg.industries import CustomerServiceMG, Message, TicketPriority
    mg = CustomerServiceMG()
    # 5 个工单
    msgs = [
        Message(channel="email", content="我的冰箱不制冷了, 急!", sender="alice@example.com"),
        Message(channel="im", content="洗衣机 E2 错误代码", sender="bob"),
        Message(channel="web", content="空调外机漏水", sender="carol"),
        Message(channel="sms", content="服务态度投诉", sender="dave"),
        Message(channel="email", content="发票问题", sender="eve@example.com"),
    ]
    tickets = [mg.ingest(m) for m in msgs]
    assert len(tickets) == 5
    # 分配
    for i, t in enumerate(tickets):
        mg.assign(t, f"agent-{i+1:03d}")
    # 升级紧急的
    mg.escalate(tickets[0])
    assert tickets[0].priority == TicketPriority.URGENT
    # 自动回复
    auto = mg.auto_reply(tickets[0])
    assert auto is not None
    print(f"  [OK] 故事 3: 美佳客服 - 5 工单, 5 分配, 1 升级, 1 自动回复")
    return tickets


# ============================================================
# 故事 4: 阿强自媒体
# ============================================================

def test_story4_aqiang_media():
    """阿强 (深圳, MCN 美食博主) 周更: 选题 -> 写稿 -> 配图 -> 视频 -> 多平台发布."""
    from mg.industries import MediaMG, PublishPlatform
    mg = MediaMG()
    # 选题
    topics = mg.select_topic("美食探店", count=3)
    assert len(topics) == 3
    # 写稿
    article = mg.write_article(topics[0], words=2000)
    assert article.body != ""
    # 配图
    image = mg.generate_image("川菜馆外观")
    assert image.media_urls
    # 视频
    video = mg.make_video("10 分钟探店实拍")
    assert video.media_urls
    # 多平台发布
    platforms = [PublishPlatform.WECHAT, PublishPlatform.XIAOHONGSHU, PublishPlatform.DOUYIN]
    results = [mg.publish(article, p) for p in platforms]
    success = sum(1 for r in results if r.success)
    assert success == 3
    print(f"  [OK] 故事 4: 阿强自媒体 - 3 选题, 1 稿 2k 字, 3 平台发布")
    return results


# ============================================================
# 故事 5: 林老师编程课 (新增教育行业)
# ============================================================

def test_story5_lin_teacher_coding():
    """林老师 (杭州, 少儿编程机构) 50 个学生, 课程 + 作业 + 答疑."""
    from mg.industries import EducationMG, Course, Homework, Student, CourseStatus
    mg = EducationMG()
    # 课程
    course = mg.create_course(
        name="Scratch 入门",
        teacher="林老师",
        level="beginner",
        lessons=12,
    )
    assert course.status == CourseStatus.ACTIVE
    # 学生
    students = [mg.enroll(course, name=f"学生-{i}") for i in range(5)]
    assert len(students) == 5
    # 布置作业
    hw = mg.assign_homework(course, title="第 1 课: 猫鼠游戏", due_days=7)
    assert hw.due_days == 7
    # 提交
    submission = mg.submit_homework(hw, students[0], code="when flag clicked...")
    assert submission.grade is not None
    print(f"  [OK] 故事 5: 林老师编程课 - 1 课程 5 学生, 1 作业, 1 提交")
    return course


# ============================================================
# Main
# ============================================================

def main() -> int:
    tests = [
        test_story1_li_kyoto_7_days,
        test_story2_wang_sichuan,
        test_story3_meijia_service,
        test_story4_aqiang_media,
        test_story5_lin_teacher_coding,
    ]
    print("=" * 60)
    print("MG 5 个真实用户故事 (W42 #18)")
    print("=" * 60)
    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except AssertionError as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
        except Exception as e:
            failed += 1
            print(f"  [ERR]  {t.__name__}: {type(e).__name__}: {e}")
    print()
    print(f"Total: {len(tests)} stories")
    if passed == len(tests):
        print("[OK] All 5 user stories completed end-to-end")
        return 0
    print(f"[FAIL] {failed} stories failed")
    return 1

if __name__ == "__main__":
    sys.exit(main())
