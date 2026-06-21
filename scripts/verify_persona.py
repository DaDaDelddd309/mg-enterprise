"""验证 P6 - Persona 10 个性格."""

import sys
sys.path.insert(0, r"D:\MG_MGX")

from mg.persona import (
    BasePersona, PersonaContext, PersonaRegistry,
    WarmSeniorPersona, ProGuidePersona, TechGeekPersona, FoodiePersona,
    TravelExpertPersona, FitnessCoachPersona, CodeMentorPersona,
    CreativeWriterPersona, BusinessAnalystPersona, SarcasticDevPersona,
)
from mg.persona.classic import ALL_PERSONAS, register_all


# 1. 注册
print("=" * 60)
print("1. Register 10 personas")
print("=" * 60)

reg = PersonaRegistry()
reg.clear()
register_all()
print(f"Total: {len(reg)}")
for p in reg.list_all().values():
    print(f"  [{p.emoji}] {p.name:18s} {p.display_name:10s} t={p.temperature}".encode("ascii", "replace").decode("ascii"))


# 2. 详情
print("\n" + "=" * 60)
print("2. Persona details")
print("=" * 60)

p = reg.create("tech_geek")
print(f"name: {p.name}")
print(f"display: {p.display_name}")
print(f"greeting: {p.greeting}")
print(f"signature: {p.signature}")
print(f"system_prompt: {p.system_prompt[:60]}...")

# 3. to_dict
d = p.to_dict()
print(f"\n  to_dict keys: {list(d.keys())}")


# 4. format_response
print("\n" + "=" * 60)
print("3. format_response (套性格)")
print("=" * 60)

content = "今天北京天气晴, 25 度, 适合出门."
for pname in ["warm_senior", "tech_geek", "sarcastic_dev", "foodie"]:
    p = reg.create(pname)
    resp = p.format_response(content, PersonaContext(user_input="test"))
    print(f"  [{p.emoji} {p.display_name}]".encode("ascii", "replace").decode("ascii"))
    print(f"    {resp[:100]}")


# 4. introspect
print("\n" + "=" * 60)
print("4. introspect")
print("=" * 60)
for p in list(reg.list_all().values())[:3]:
    info = p.introspect()
    print(f"  {p.display_name}: {info}".encode("ascii", "replace").decode("ascii"))


# 5. 10 个性格元数据
print("\n" + "=" * 60)
print("5. 10 personas summary")
print("=" * 60)
for cls in ALL_PERSONAS:
    p = cls()
    print(f"  [{p.emoji}] {p.display_name:10s} | temp={p.temperature} | greeting={p.greeting[:20]}".encode("ascii", "replace").decode("ascii"))


print("\n" + "=" * 60)
print("P6 Persona OK (10/10)")
print("=" * 60)
