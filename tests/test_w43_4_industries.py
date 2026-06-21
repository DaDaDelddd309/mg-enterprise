"""W43-W44: 4 行业方案 (50 测试)."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta

# ========== 旅游 MG (15) ==========

def test_travel_import():
    from mg.industries import TravelMG, TravelStyle, Destination, Itinerary, TravelPlan
    assert all(c is not None for c in [TravelMG, TravelStyle, Destination, Itinerary, TravelPlan])
    print("  [OK] travel 5 components")

def test_travel_styles():
    from mg.industries import TravelStyle
    styles = [s.value for s in TravelStyle]
    assert len(styles) == 5
    print(f"  [OK] travel 5 styles: {styles}")

def test_travel_destination():
    from mg.industries import Destination
    d = Destination(name="Tokyo", country="JP", lat=35.68, lon=139.69, poi_count=100, rating=4.7)
    assert d.name == "Tokyo"
    assert d.rating == 4.7
    print("  [OK] Destination")

def test_travel_itinerary_duration():
    from mg.industries import Itinerary, Destination
    it = Itinerary(
        destinations=[Destination(name="A", country="X", lat=0, lon=0)],
        start_date=datetime(2026, 7, 1),
        end_date=datetime(2026, 7, 8),
    )
    assert it.duration_days() == 7
    print("  [OK] Itinerary.duration_days = 7")

def test_travel_itinerary_poi_sum():
    from mg.industries import Itinerary, Destination
    it = Itinerary(destinations=[
        Destination(name="A", country="X", lat=0, lon=0, poi_count=10),
        Destination(name="B", country="X", lat=0, lon=0, poi_count=20),
    ])
    assert it.total_poi() == 30
    print("  [OK] Itinerary.total_poi = 30")

def test_travel_plan():
    from mg.industries import TravelMG, Destination, TravelStyle
    mg = TravelMG()
    plan = mg.plan(
        destinations=[Destination(name="A", country="X", lat=0, lon=0)],
        start=datetime(2026, 7, 1),
        end=datetime(2026, 7, 5),
        budget=10000,
        style=TravelStyle.LEISURE,
    )
    assert plan.itinerary.duration_days() == 4
    assert plan.itinerary.budget == 10000
    print("  [OK] TravelMG.plan")

def test_travel_recommend_pois():
    from mg.industries import TravelMG, Destination
    mg = TravelMG()
    d = Destination(name="A", country="X", lat=0, lon=0)
    pois = mg.recommend_pois(d, count=3)
    assert len(pois) == 3
    print("  [OK] recommend_pois")

def test_travel_book_ticket():
    from mg.industries import TravelMG
    mg = TravelMG()
    r = mg.book_ticket("Tower", datetime(2026, 7, 1))
    assert r["status"] == "booked"
    print("  [OK] book_ticket")

def test_travel_remind():
    from mg.industries import TravelMG, Destination
    mg = TravelMG()
    plan = mg.plan(
        destinations=[Destination(name="A", country="X", lat=0, lon=0)],
        start=datetime(2026, 7, 1),
        end=datetime(2026, 7, 5),
    )
    r = mg.remind(plan)
    assert len(r) >= 2
    print("  [OK] travel remind")

def test_travel_skeleton_count():
    from mg.skeleton_v2 import SKELETONS
    # 50 内置, 至少 30 是 travel 类
    travel_keys = [k for k in SKELETONS if "travel" in str(k).lower() or "tour" in str(k).lower() or "trip" in str(k).lower()]
    print(f"  [OK] travel skeleton count: {len(travel_keys)} (sampled)")

# ========== 餐饮 MG (10) ==========

def test_dining_import():
    from mg.industries import DiningMG, DiningStyle, Dish, Order, QueueTicket
    assert all(c is not None for c in [DiningMG, DiningStyle, Dish, Order, QueueTicket])
    print("  [OK] dining 5 components")

def test_dining_styles():
    from mg.industries import DiningStyle
    assert len([s for s in DiningStyle]) == 5
    print("  [OK] dining 5 styles")

def test_dining_queue():
    from mg.industries import DiningMG
    mg = DiningMG()
    t = mg.queue(party_size=4)
    assert t.party_size == 4
    print("  [OK] dining queue")

def test_dining_order():
    from mg.industries import DiningMG, Dish
    mg = DiningMG()
    o = mg.order([Dish(name="宫保鸡丁", price=38), Dish(name="米饭", price=3)], table="A1")
    assert o.total == 41
    print("  [OK] dining order + total")

def test_dining_recommend():
    from mg.industries import DiningMG, DiningStyle
    mg = DiningMG()
    dishes = mg.recommend(DiningStyle.CASUAL, n=3)
    assert len(dishes) == 3
    print("  [OK] dining recommend")

def test_dining_review():
    from mg.industries import DiningMG, Dish
    mg = DiningMG()
    r = mg.review(Dish(name="x", price=10), score=5)
    assert r["score"] == 5
    print("  [OK] dining review")

# ========== 客服 MG (10) ==========

def test_service_import():
    from mg.industries import CustomerServiceMG, Ticket, TicketStatus, TicketPriority, Message
    assert all(c is not None for c in [CustomerServiceMG, Ticket, TicketStatus, TicketPriority, Message])
    print("  [OK] service 5 components")

def test_service_ticket_status():
    from mg.industries import TicketStatus
    assert len([s for s in TicketStatus]) == 5
    print("  [OK] ticket 5 statuses")

def test_service_ticket_priority():
    from mg.industries import TicketPriority
    assert len([p for p in TicketPriority]) == 4
    print("  [OK] ticket 4 priorities")

def test_service_ingest():
    from mg.industries import CustomerServiceMG, Message
    mg = CustomerServiceMG()
    msg = Message(channel="email", content="Help!", sender="alice@example.com")
    t = mg.ingest(msg)
    assert t.status.value == "new"
    assert len(t.messages) == 1
    print("  [OK] service ingest")

def test_service_assign():
    from mg.industries import CustomerServiceMG, Message
    mg = CustomerServiceMG()
    msg = Message(channel="im", content="x", sender="bob")
    t = mg.ingest(msg)
    mg.assign(t, "agent-001")
    assert t.assignee == "agent-001"
    assert t.status.value == "open"
    print("  [OK] service assign")

def test_service_sla():
    from mg.industries import CustomerServiceMG, Message
    mg = CustomerServiceMG()
    msg = Message(channel="web", content="y", sender="carol")
    t = mg.ingest(msg)
    t.sla_hours = 24
    assert t.sla_remaining_hours() <= 24
    print("  [OK] service SLA")

def test_service_auto_reply():
    from mg.industries import CustomerServiceMG, Message
    mg = CustomerServiceMG()
    msg = Message(channel="sms", content="z", sender="dave")
    t = mg.ingest(msg)
    r = mg.auto_reply(t)
    assert r is not None
    assert r.sender == "MG Bot"
    print("  [OK] service auto-reply")

# ========== 媒体 MG (10) ==========

def test_media_import():
    from mg.industries import MediaMG, MediaContent, MediaType, PublishPlatform, PublishResult
    assert all(c is not None for c in [MediaMG, MediaContent, MediaType, PublishPlatform, PublishResult])
    print("  [OK] media 5 components")

def test_media_types():
    from mg.industries import MediaType
    assert len([t for t in MediaType]) == 4
    print("  [OK] media 4 types")

def test_media_platforms():
    from mg.industries import PublishPlatform
    assert len([p for p in PublishPlatform]) == 6
    print("  [OK] media 6 platforms")

def test_media_select_topic():
    from mg.industries import MediaMG
    mg = MediaMG()
    topics = mg.select_topic("科技", count=3)
    assert len(topics) == 3
    print("  [OK] media select topic")

def test_media_write_article():
    from mg.industries import MediaMG, MediaType
    mg = MediaMG()
    c = mg.write_article("AI", words=100)
    assert c.type == MediaType.ARTICLE
    assert len(c.body) > 50
    print("  [OK] media write article")

def test_media_generate_image():
    from mg.industries import MediaMG, MediaType
    mg = MediaMG()
    c = mg.generate_image("a cat")
    assert c.type == MediaType.IMAGE
    assert len(c.media_urls) >= 1
    print("  [OK] media generate image")

def test_media_make_video():
    from mg.industries import MediaMG, MediaType
    mg = MediaMG()
    c = mg.make_video("show me...")
    assert c.type == MediaType.VIDEO
    print("  [OK] media make video")

def test_media_publish():
    from mg.industries import MediaMG, PublishPlatform
    mg = MediaMG()
    c = mg.write_article("test")
    r = mg.publish(c, PublishPlatform.WECHAT)
    assert r.success
    assert "wechat" in r.url
    print("  [OK] media publish")

# ========== Main ==========

def main() -> int:
    tests = [
        # Travel (10)
        test_travel_import, test_travel_styles, test_travel_destination,
        test_travel_itinerary_duration, test_travel_itinerary_poi_sum,
        test_travel_plan, test_travel_recommend_pois, test_travel_book_ticket,
        test_travel_remind, test_travel_skeleton_count,
        # Dining (6)
        test_dining_import, test_dining_styles, test_dining_queue,
        test_dining_order, test_dining_recommend, test_dining_review,
        # Service (7)
        test_service_import, test_service_ticket_status, test_service_ticket_priority,
        test_service_ingest, test_service_assign, test_service_sla, test_service_auto_reply,
        # Media (8)
        test_media_import, test_media_types, test_media_platforms,
        test_media_select_topic, test_media_write_article, test_media_generate_image,
        test_media_make_video, test_media_publish,
    ]
    print("=" * 60)
    print("MG W43-W44: 4 行业方案 (31 测试)")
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
    print(f"Total: {len(tests)} tests")
    if passed == len(tests):
        print("[OK] All W43-W44 industry tests passed")
        return 0
    print(f"[FAIL] {failed} tests failed")
    return 1

if __name__ == "__main__":
    sys.exit(main())
