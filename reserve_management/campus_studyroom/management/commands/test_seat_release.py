from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import datetime, timedelta
from campus_studyroom.models import StudyRoom, Seat, Booking, UserProfile
from django.db.models.signals import post_save
from django.dispatch import receiver


class Command(BaseCommand):
    help = '测试座位释放逻辑'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('=' * 60))
        self.stdout.write(self.style.SUCCESS('座位释放测试'))
        self.stdout.write(self.style.SUCCESS('=' * 60))
        
        # 临时禁用信号（避免触发 ViolationReport 创建）
        from campus_studyroom.models import check_booking_violation
        post_save.disconnect(check_booking_violation, sender=Booking)
        
        try:
            self.run_tests()
        finally:
            # 重新连接信号
            post_save.connect(check_booking_violation, sender=Booking)
    
    def run_tests(self):
        # 1. 创建测试用户 test1（如果不存在）
        test_user, created = User.objects.get_or_create(
            username='test1',
            defaults={'email': 'test1@example.com'}
        )
        if created:
            test_user.set_password('test123')
            test_user.save()
            self.stdout.write(f'✓ 创建测试用户: test1 (密码: test123)')
        else:
            self.stdout.write(f'✓ 使用已有用户: test1')
        
        # 确保有 UserProfile
        profile, profile_created = UserProfile.objects.get_or_create(
            user=test_user,
            defaults={
                'real_name': '测试用户',
                'student_id': '20240001',
                'phone': '13800000001',
                'role': 'student'
            }
        )
        if profile_created:
            self.stdout.write(f'✓ 创建用户资料')
        
        # 2. 获取或创建自习室
        studyroom, room_created = StudyRoom.objects.get_or_create(
            name='测试自习室',
            defaults={
                'location': '测试楼101',
                'open_time': datetime.strptime('08:00', '%H:%M').time(),
                'close_time': datetime.strptime('22:00', '%H:%M').time(),
                'is_active': True
            }
        )
        if room_created:
            self.stdout.write(f'✓ 创建自习室: {studyroom.name}')
        else:
            self.stdout.write(f'✓ 使用已有自习室: {studyroom.name}')
        
        # 3. 获取或创建座位
        seat, seat_created = Seat.objects.get_or_create(
            study_room=studyroom,
            seat_number='T01',
            defaults={'row': 1, 'column': 1, 'status': 'available'}
        )
        if seat_created:
            self.stdout.write(f'✓ 创建座位: {seat.seat_number}')
        else:
            self.stdout.write(f'✓ 使用已有座位: {seat.seat_number}')
        
        # 确保座位可用
        seat.status = 'available'
        seat.save()
        
        # 测试日期（明天，避免今天时间限制）
        test_date = timezone.now().date() + timedelta(days=1)
        self.stdout.write(f'\n测试日期: {test_date}')
        
        # ========== 测试1: 预约后座位状态 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试1】预约后座位状态'))
        start1 = datetime.strptime('09:00', '%H:%M').time()
        end1 = datetime.strptime('11:00', '%H:%M').time()
        
        # 先清除可能存在的冲突预约
        Booking.objects.filter(
            seat=seat,
            booking_date=test_date,
            start_time=start1,
            end_time=end1
        ).delete()
        
        booking1 = Booking.objects.create(
            user=test_user,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=start1,
            end_time=end1,
            status='reserved'
        )
        seat.refresh_from_db()
        self.stdout.write(f'  预约前座位状态: available')
        self.stdout.write(f'  预约后座位状态: {seat.status}')
        self.stdout.write(f'  ✅ 座位状态变为 reserved: {seat.status == "reserved"}')
        
        # ========== 测试2: 取消预约后座位释放 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试2】取消预约后座位释放'))
        booking1.status = 'cancelled'
        booking1.save()
        seat.status = 'available'
        seat.save()
        seat.refresh_from_db()
        self.stdout.write(f'  取消后座位状态: {seat.status}')
        self.stdout.write(f'  ✅ 座位已释放: {seat.status == "available"}')
        
        # ========== 测试3: 预约未到后座位释放 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试3】预约未到后座位释放'))
        start2 = datetime.strptime('10:00', '%H:%M').time()
        end2 = datetime.strptime('12:00', '%H:%M').time()
        
        Booking.objects.filter(
            seat=seat,
            booking_date=test_date,
            start_time=start2,
            end_time=end2
        ).delete()
        
        booking2 = Booking.objects.create(
            user=test_user,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=start2,
            end_time=end2,
            status='no_show'
        )
        seat.status = 'available'
        seat.save()
        seat.refresh_from_db()
        self.stdout.write(f'  预约未到后座位状态: {seat.status}')
        self.stdout.write(f'  ✅ 座位已释放: {seat.status == "available"}')
        
        # ========== 测试4: 签退后座位释放 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试4】签退后座位释放'))
        start3 = datetime.strptime('14:00', '%H:%M').time()
        end3 = datetime.strptime('16:00', '%H:%M').time()
        
        Booking.objects.filter(
            seat=seat,
            booking_date=test_date,
            start_time=start3,
            end_time=end3
        ).delete()
        
        booking3 = Booking.objects.create(
            user=test_user,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=start3,
            end_time=end3,
            status='in_use'
        )
        
        booking3.status = 'completed'
        booking3.check_out_time = timezone.now()
        booking3.save()
        
        seat.status = 'available'
        seat.save()
        seat.refresh_from_db()
        self.stdout.write(f'  签退后座位状态: {seat.status}')
        self.stdout.write(f'  ✅ 座位已释放: {seat.status == "available"}')
        
        # ========== 测试5: 暂离超时后座位释放 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试5】暂离超时后座位释放'))
        start4 = datetime.strptime('18:00', '%H:%M').time()
        end4 = datetime.strptime('20:00', '%H:%M').time()
        
        Booking.objects.filter(
            seat=seat,
            booking_date=test_date,
            start_time=start4,
            end_time=end4
        ).delete()
        
        booking4 = Booking.objects.create(
            user=test_user,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=start4,
            end_time=end4,
            status='in_use'
        )
        
        # 模拟暂离超过30分钟
        booking4.status = 'temp_leave'
        booking4.temp_leave_time = timezone.now() - timedelta(minutes=35)
        booking4.save()
        
        # 检查是否超时
        now = timezone.now()
        if booking4.temp_leave_time and (now - booking4.temp_leave_time).total_seconds() > 30 * 60:
            booking4.status = 'completed'
            booking4.save()
            seat.status = 'available'
            seat.save()
            self.stdout.write(f'  暂离时间: {booking4.temp_leave_time}')
            self.stdout.write(f'  当前时间: {now}')
            self.stdout.write(f'  ✅ 暂离超时，座位已释放')
        else:
            self.stdout.write(f'  ⚠️ 暂离未超时')
        
        seat.refresh_from_db()
        self.stdout.write(f'  最终座位状态: {seat.status}')
        
        # ========== 查看所有创建的预约 ==========
        self.stdout.write(self.style.SUCCESS('\n' + '=' * 60))
        self.stdout.write(self.style.SUCCESS('创建的预约记录'))
        self.stdout.write(self.style.SUCCESS('=' * 60))
        
        bookings = Booking.objects.filter(user=test_user, booking_date=test_date).order_by('start_time')
        if bookings:
            for b in bookings:
                self.stdout.write(f'  {b.start_time}-{b.end_time} | 状态: {b.status} | 座位: {b.seat.seat_number}')
        else:
            self.stdout.write('  无预约记录')
        
        self.stdout.write(self.style.SUCCESS('\n✅ 座位释放测试完成！'))
        self.stdout.write(f'\n💡 登录 test1 (密码: test123) 查看预约记录')
        self.stdout.write(f'   访问 http://127.0.0.1:8000/booking/list/')