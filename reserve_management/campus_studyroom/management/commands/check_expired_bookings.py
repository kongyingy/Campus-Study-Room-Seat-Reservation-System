from django.core.management.base import BaseCommand
from django.utils import timezone
from django.contrib.auth.models import User
from datetime import datetime, timedelta
from campus_studyroom.models import Booking, ViolationReport
from django.db.models import Q

class Command(BaseCommand):
    help = '检查过期预约并自动处理（包括未签到、超时使用、暂离超时）'

    def handle(self, *args, **options):
        now = timezone.now()
        today = now.date()
        current_time = now.time()
        
        # 获取或创建一个系统用户作为举报人
        system_user, created = User.objects.get_or_create(
            username='system',
            defaults={
                'email': 'system@localhost',
                'is_active': True
            }
        )
        if created:
            system_user.set_unusable_password()
            system_user.save()
        
        total_count = 0
        reserved_count = 0
        in_use_count = 0
        temp_leave_count = 0
        
        # ==================== 1. 预约未到（扣20分）====================
        expired_reserved = Booking.objects.filter(
            Q(booking_date__lt=today) | 
            Q(booking_date=today, end_time__lt=current_time),
            status='reserved',
            check_in_time__isnull=True
        )
        
        for booking in expired_reserved:
            booking.status = 'no_show'
            booking.save()
            
            seat = booking.seat
            seat.status = 'available'
            seat.save()
            
            # 预约未到扣20分
            ViolationReport.objects.create(
                reporter=system_user,
                offender=booking.user,
                booking=booking,
                violation_type='no_show',
                description=f'系统自动检测：预约未到（预约时间：{booking.start_time.strftime("%H:%M")}-{booking.end_time.strftime("%H:%M")}，未在规定时间内签到）',
                status='verified',
                points_deducted=20,
            )
            
            profile = booking.user.userprofile
            profile.credit_score = max(0, profile.credit_score - 20)
            profile.total_violations += 1
            profile.save()
            
            reserved_count += 1
            total_count += 1
            
            self.stdout.write(
                self.style.WARNING(f'预约 {booking.id} 预约未到，已扣除20分')
            )
        
        # ==================== 2. 超时未签退/早退（扣5分）====================
        expired_in_use = Booking.objects.filter(
            Q(booking_date__lt=today) | 
            Q(booking_date=today, end_time__lt=current_time),
            status='in_use'
        )
        
        for booking in expired_in_use:
            booking.status = 'completed'
            booking.save()
            
            seat = booking.seat
            seat.status = 'available'
            seat.save()
            
            # 早退扣5分
            ViolationReport.objects.create(
                reporter=system_user,
                offender=booking.user,
                booking=booking,
                violation_type='early_checkout',
                description=f'系统自动检测：早退/超时未签退（预约结束时间：{booking.end_time.strftime("%H:%M")}，超过规定时间未签退）',
                status='verified',
                points_deducted=5,
            )
            
            profile = booking.user.userprofile
            profile.credit_score = max(0, profile.credit_score - 5)
            profile.total_violations += 1
            profile.save()
            
            in_use_count += 1
            total_count += 1
            
            self.stdout.write(
                self.style.WARNING(f'预约 {booking.id} 早退/超时未签退，已扣除5分')
            )
        
        # ==================== 3. 暂离超时（按早退处理，扣5分）====================
        temp_leave_expired = Booking.objects.filter(
            status='temp_leave',
            temp_leave_time__lt=now - timedelta(minutes=30)
        )
        
        for booking in temp_leave_expired:
            booking.status = 'completed'
            booking.save()
            
            seat = booking.seat
            seat.status = 'available'
            seat.save()
            
            leave_duration = (now - booking.temp_leave_time).seconds // 60
            
            # 暂离超时按早退处理，扣5分
            ViolationReport.objects.create(
                reporter=system_user,
                offender=booking.user,
                booking=booking,
                violation_type='early_checkout',
                description=f'系统自动检测：暂离超时未返回（暂离时长：{leave_duration}分钟，超过30分钟限制）',
                status='verified',
                points_deducted=5,
            )
            
            profile = booking.user.userprofile
            profile.credit_score = max(0, profile.credit_score - 5)
            profile.total_violations += 1
            profile.save()
            
            temp_leave_count += 1
            total_count += 1
            
            self.stdout.write(
                self.style.WARNING(f'预约 {booking.id} 暂离超时（{leave_duration}分钟），已扣除5分')
            )
        
        # ==================== 输出统计结果 ====================
        self.stdout.write(self.style.SUCCESS('=' * 60))
        self.stdout.write(self.style.SUCCESS(f'总处理预约数：{total_count}'))
        self.stdout.write(self.style.SUCCESS(f'   - 预约未到（扣20分）：{reserved_count}'))
        self.stdout.write(self.style.SUCCESS(f'   - 早退/超时使用（扣5分）：{in_use_count}'))
        self.stdout.write(self.style.SUCCESS(f'   - 暂离超时（扣5分）：{temp_leave_count}'))
        self.stdout.write(self.style.SUCCESS('=' * 60))