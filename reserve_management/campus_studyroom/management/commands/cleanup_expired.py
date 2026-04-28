# reserve_management/campus_studyroom/management/commands/cleanup_expired.py
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import datetime
from django.db import transaction
from django.apps import apps


class Command(BaseCommand):
    help = '清理过期预约并释放座位'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            dest='dry_run',  # 添加dest参数，指定选项名称
            help='模拟运行，不实际修改数据',
        )
        parser.add_argument(
            '--user',
            type=int,
            dest='user_id',  # 指定dest参数
            help='只清理指定用户的预约（用户ID）',
        )
    
    def handle(self, *args, **options):
        # 获取模型
        try:
            Booking = apps.get_model('campus_studyroom', 'Booking')
            Seat = apps.get_model('campus_studyroom', 'Seat')
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'❌ 无法加载模型: {str(e)}'))
            return
        
        dry_run = options.get('dry_run', False)  # 使用get方法，避免KeyError
        user_id = options.get('user_id')  # 注意这里使用user_id而不是user
        now = timezone.now()
        
        # 构建查询
        query = {'status': 'reserved'}
        if user_id:
            query['user_id'] = user_id
        
        bookings = Booking.objects.filter(**query)
        
        if not bookings.exists():
            self.stdout.write(self.style.SUCCESS('没有需要清理的预约'))
            return
        
        cleaned_count = 0
        
        for booking in bookings:
            try:
                booking_datetime = datetime.combine(booking.booking_date, booking.start_time)
                booking_datetime = timezone.make_aware(booking_datetime)
            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(f'预约 {booking.id} 时间格式错误: {str(e)}')
                )
                continue
            
            if now > booking_datetime:
                if dry_run:
                    self.stdout.write(
                        f'[模拟] 将清理预约 ID {booking.id}: '
                        f'{booking.study_room.name} - 座位 {booking.seat.seat_number} '
                        f'({booking.booking_date} {booking.start_time})'
                    )
                else:
                    try:
                        with transaction.atomic():
                            booking.status = 'cancelled'
                            booking.save()
                            
                            seat = booking.seat
                            seat.status = 'available'
                            seat.save()
                        
                        cleaned_count += 1
                        self.stdout.write(
                            self.style.SUCCESS(
                                f'✅ 已清理预约 ID {booking.id}: '
                                f'{booking.study_room.name} - 座位 {booking.seat.seat_number}'
                            )
                        )
                    except Exception as e:
                        self.stdout.write(
                            self.style.ERROR(
                                f'❌ 清理预约 {booking.id} 时出错: {str(e)}'
                            )
                        )
        
        if dry_run:
            self.stdout.write(
                self.style.WARNING(f'[模拟完成] 将清理 {cleaned_count} 个过期预约')
            )
        else:
            self.stdout.write(
                self.style.SUCCESS(f'🎉 清理完成！共清理 {cleaned_count} 个过期预约')
            )