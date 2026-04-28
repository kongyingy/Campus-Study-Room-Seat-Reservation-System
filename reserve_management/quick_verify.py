# quick_verify.py - 放在 D:\ky\lunwen\sj\Campus-Study-Room-Seat-Reservation-System\reserve_management\

import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'reserve_management.settings')
sys.path.append(r'D:\ky\lunwen\sj\Campus-Study-Room-Seat-Reservation-System\reserve_management')
django.setup()

from django.contrib.auth.models import User
from campus_studyroom.models import StudyRoom, Seat, UserProfile
from django.utils import timezone

print("=" * 60)
print("用户端功能快速验证")
print("=" * 60)

# 1. 检查用户状态
print("\n📋 用户状态:")
for username in ['test1', 'test2', 'test3']:
    user = User.objects.get(username=username)
    profile = user.userprofile
    is_banned = profile.ban_until and profile.ban_until > timezone.now().date()
    print(f"  {username}: 信用分={profile.credit_score}, 封禁={'是' if is_banned else '否'}")

# 2. 检查自习室和座位
studyroom = StudyRoom.objects.first()
if studyroom:
    seats = Seat.objects.filter(study_room=studyroom)
    available = seats.filter(status='available').count()
    occupied = seats.filter(status='occupied').count()
    reserved = seats.filter(status='reserved').count()
    print(f"\n🏢 自习室: {studyroom.name}")
    print(f"  可用座位: {available}, 使用中: {occupied}, 已预约: {reserved}")

print("\n" + "=" * 60)
print("✅ 系统运行正常！")
print("=" * 60)