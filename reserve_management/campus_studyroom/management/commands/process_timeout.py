# D:\ky\lunwen\sj\Campus-Study-Room-Seat-Reservation-System\reserve_management\campus_studyroom\management\commands\handle_timeout_bookings.py

from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import datetime, timedelta
from django.db import transaction
from django.contrib.auth.models import User
import logging

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = '处理超时预约（暂离超时、超时未签退、预约未到）'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='只检查，不实际执行')
        parser.add_argument('--verbose', action='store_true', help='显示详细信息')

    def handle(self, *args, **options):
        # 在这里导入模型，避免作用域问题
        from campus_studyroom.models import Booking, UserProfile, ViolationReport
        
        dry_run = options['dry_run']
        verbose = options['verbose']
        
        now = timezone.localtime(timezone.now())
        today = now.date()
        
        self.stdout.write(self.style.SUCCESS('=' * 60))
        self.stdout.write(f'[{now.strftime("%Y-%m-%d %H:%M:%S")}] 处理超时预约...')
        if dry_run:
            self.stdout.write('（仅检查模式，不会实际修改数据）')
        self.stdout.write('=' * 60)
        
        # 获取系统用户
        system_user, _ = User.objects.get_or_create(
            username='system',
            defaults={'email': 'system@campus.com', 'is_active': True}
        )
        if system_user.pk and not hasattr(system_user, 'userprofile'):
            UserProfile.objects.get_or_create(
                user=system_user,
                defaults={'real_name': '系统', 'role': 'admin', 'credit_score': 100}
            )
        
        stats = {'temp_leave': 0, 'overdue': 0, 'no_show': 0, 'past': 0}
        
        # ========== 1. 处理暂离超时 ==========
        try:
            timeout_threshold = now - timedelta(minutes=30)
            temp_leave_bookings = Booking.objects.filter(
                status='temp_leave',
                temp_leave_time__isnull=False,
                temp_leave_time__lt=timeout_threshold
            )
            
            for booking in temp_leave_bookings:
                stats['temp_leave'] += 1
                mins = int((now - booking.temp_leave_time).total_seconds() / 60)
                
                if verbose:
                    self.stdout.write(f'  ⚠️ 暂离超时: {booking.user.username} - {booking.seat.seat_number} (暂离{mins}分钟)')
                
                if not dry_run:
                    with transaction.atomic():
                        booking.user.userprofile.deduct_credit(3, f'暂离超时 - 暂离{mins}分钟', booking)
                        booking.status = 'completed'
                        booking.completion_reason = 'temp_leave_timeout'
                        booking.points_deducted = 3
                        booking.check_out_time = now
                        booking.save()
                        booking.seat.status = 'available'
                        booking.seat.is_occupied = False
                        booking.seat.save()
                        
                        ViolationReport.objects.create(
                            reporter=system_user,
                            offender=booking.user,
                            booking=booking,
                            violation_type='temp_leave_timeout',
                            description=f'系统自动检测：暂离超过30分钟未返回，暂离时长{mins}分钟',
                            status='verified'
                        )
            
            self.stdout.write(f'✓ 暂离超时: {stats["temp_leave"]} 条')
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'暂离超时处理失败: {e}'))
            logger.error(f'暂离超时处理失败: {e}')
        
        # ========== 2. 处理预约未到 ==========
        try:
            no_show_bookings = Booking.objects.filter(
                status='reserved',
                booking_date=today,
                check_in_time__isnull=True,
                start_time__lt=now.time()
            )
            
            for booking in no_show_bookings:
                booking_start = datetime.combine(today, booking.start_time)
                if timezone.is_naive(booking_start):
                    booking_start = timezone.make_aware(booking_start)
                
                checkin_deadline = booking_start + timedelta(minutes=30)
                
                if now >= checkin_deadline:
                    stats['no_show'] += 1
                    mins = int((now - booking_start).total_seconds() / 60)
                    
                    if verbose:
                        self.stdout.write(f'  ⚠️ 预约未到: {booking.user.username} - {booking.seat.seat_number} (预约{booking.start_time}，已过{mins}分钟)')
                    
                    if not dry_run:
                        with transaction.atomic():
                            booking.user.userprofile.deduct_credit(10, f'预约未到 - {booking.start_time}', booking)
                            booking.status = 'no_show'
                            booking.completion_reason = 'no_show'
                            booking.points_deducted = 10
                            booking.save()
                            booking.seat.status = 'available'
                            booking.seat.is_occupied = False
                            booking.seat.save()
                            
                            ViolationReport.objects.get_or_create(
                                reporter=system_user,
                                offender=booking.user,
                                booking=booking,
                                violation_type='no_show',
                                defaults={
                                    'description': f'系统自动检测：预约{booking.start_time}开始，签到截止时间{checkin_deadline.strftime("%H:%M")}未签到',
                                    'status': 'verified'
                                }
                            )
                else:
                    if verbose:
                        wait_minutes = int((checkin_deadline - now).total_seconds() / 60)
                        self.stdout.write(f'  ⏰ 预约未到判定中: {booking.user.username} (预约{booking.start_time}，{wait_minutes}分钟后判定)')
            
            self.stdout.write(f'✓ 预约未到: {stats["no_show"]} 条')
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'预约未到处理失败: {e}'))
            logger.error(f'预约未到处理失败: {e}')
        
        # ========== 3. 处理超时未签退 ==========
        try:
            overdue_bookings = Booking.objects.filter(
                status='in_use',
                booking_date=today,
                check_out_time__isnull=True,
                end_time__lt=now.time()
            )
            
            for booking in overdue_bookings:
                booking_end = datetime.combine(today, booking.end_time)
                if timezone.is_naive(booking_end):
                    booking_end = timezone.make_aware(booking_end)
                
                checkout_deadline = booking_end + timedelta(minutes=30)
                
                if now >= checkout_deadline:
                    stats['overdue'] += 1
                    mins = int((now - booking_end).total_seconds() / 60)
                    
                    if verbose:
                        self.stdout.write(f'  ⚠️ 超时未签退: {booking.user.username} - {booking.seat.seat_number} (预约结束{booking.end_time}，超时{mins}分钟)')
                    
                    if not dry_run:
                        with transaction.atomic():
                            booking.user.userprofile.deduct_credit(3, f'超时未签退 - 超时{mins}分钟', booking)
                            booking.status = 'completed'
                            booking.completion_reason = 'checkout_timeout'
                            booking.points_deducted = 3
                            booking.check_out_time = now
                            booking.save()
                            booking.seat.status = 'available'
                            booking.seat.is_occupied = False
                            booking.seat.save()
                            
                            ViolationReport.objects.create(
                                reporter=system_user,
                                offender=booking.user,
                                booking=booking,
                                violation_type='checkout_timeout',
                                description=f'系统自动检测：预约结束{booking.end_time}后超时{mins}分钟未签退',
                                status='verified'
                            )
                else:
                    if verbose:
                        wait_minutes = int((checkout_deadline - now).total_seconds() / 60)
                        self.stdout.write(f'  ⏰ 超时未签退判定中: {booking.user.username} (预约结束{booking.end_time}，{wait_minutes}分钟后判定)')
            
            self.stdout.write(f'✓ 超时未签退: {stats["overdue"]} 条')
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'超时未签退处理失败: {e}'))
            logger.error(f'超时未签退处理失败: {e}')
        
        # ========== 4. 清理过期遗漏 ==========
        try:
            past_bookings = Booking.objects.filter(
                booking_date__lt=today,
                status__in=['reserved', 'in_use', 'temp_leave']
            )
            
            for booking in past_bookings:
                stats['past'] += 1
                
                if verbose:
                    self.stdout.write(f'  ⚠️ 过期遗漏清理: {booking.user.username} - {booking.seat.seat_number} (日期: {booking.booking_date})')
                
                if not dry_run:
                    with transaction.atomic():
                        booking.status = 'completed'
                        booking.completion_reason = 'expired_cleanup'
                        booking.check_out_time = now
                        booking.save()
                        booking.seat.status = 'available'
                        booking.seat.is_occupied = False
                        booking.seat.save()
            
            self.stdout.write(f'✓ 过期遗漏清理: {stats["past"]} 条')
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'过期遗漏清理失败: {e}'))
            logger.error(f'过期遗漏清理失败: {e}')
        
        total = sum(stats.values())
        self.stdout.write(self.style.SUCCESS('\n' + '=' * 60))
        self.stdout.write(f'处理完成！共处理 {total} 条')
        self.stdout.write(f'  - 暂离超时(扣3分): {stats["temp_leave"]} 条')
        self.stdout.write(f'  - 预约未到(扣10分): {stats["no_show"]} 条')
        self.stdout.write(f'  - 超时未签退(扣3分): {stats["overdue"]} 条')
        self.stdout.write(f'  - 过期遗漏清理(不扣分): {stats["past"]} 条')
        self.stdout.write(self.style.SUCCESS('=' * 60))
        

        # ========== 5. 自动签退志愿者值班 ==========
        try:
            from campus_studyroom.models import VolunteerShift
            
            now = timezone.localtime(timezone.now())
            today = now.date()
            
            # 查找超过结束时间30分钟仍未签退的值班
            timeout_shifts = VolunteerShift.objects.filter(
                status='checked_in',
                shift_date=today,
                end_time__lt=(now - timedelta(minutes=30)).time()
            )
            
            auto_checkout_count = 0
            
            for shift in timeout_shifts:
                auto_checkout_count += 1
                
                if verbose:
                    self.stdout.write(f'  ⚠️ 自动签退值班: {shift.volunteer.username} - {shift.study_room.name} (结束时间: {shift.end_time})')
                
                if not dry_run:
                    with transaction.atomic():
                        # 计算实际工作时长（从签到时间到当前时间）
                        if shift.check_in_time:
                            duration = now - shift.check_in_time
                            hours = duration.total_seconds() / 3600
                            # 限制最大时长不超过12小时
                            hours = min(hours, 12)
                            
                            shift.volunteer.userprofile.volunteer_hours += hours
                            shift.volunteer.userprofile.save()
                            
                            # 记录信用分变动（可选）
                            from campus_studyroom.models import CreditLog
                            CreditLog.objects.create(
                                user=shift.volunteer,
                                points_change=0,  # 自动签退不加分
                                reason=f'系统自动签退 - 值班 {shift.start_time}-{shift.end_time}，工作时长{hours:.1f}小时',
                                old_score=shift.volunteer.userprofile.credit_score,
                                new_score=shift.volunteer.userprofile.credit_score,
                            )
                        
                        shift.status = 'checked_out'
                        shift.check_out_time = now
                        shift.save()
            
            self.stdout.write(f'✓ 自动签退值班: {auto_checkout_count} 条')
            
            if verbose and auto_checkout_count > 0:
                self.stdout.write(f'  已自动签退 {auto_checkout_count} 个值班')
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'自动签退值班处理失败: {e}'))
            logger.error(f'自动签退值班处理失败: {e}')
        # 显示信用分低的用户（修复报错）
        if not dry_run:
            try:
                low_credit_users = UserProfile.objects.filter(credit_score__lt=60)[:5]
                if low_credit_users:
                    self.stdout.write(self.style.WARNING('\n⚠️ 信用分低于60的用户:'))
                    for profile in low_credit_users:
                        self.stdout.write(f'  - {profile.user.username}: {profile.credit_score}分')
            except Exception as e:
                self.stdout.write(self.style.WARNING(f'无法获取信用分信息: {e}'))