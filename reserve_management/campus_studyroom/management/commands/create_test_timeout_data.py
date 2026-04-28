# D:\ky\lunwen\sj\Campus-Study-Room-Seat-Reservation-System\reserve_management\campus_studyroom\management\commands\create_test_timeout_data.py

from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import datetime, timedelta
from django.contrib.auth.models import User
from campus_studyroom.models import StudyRoom, Seat, Booking, UserProfile


class Command(BaseCommand):
    help = '创建测试超时数据'

    def add_arguments(self, parser):
        parser.add_argument('--verbose', action='store_true', help='显示详细信息')

    def handle(self, *args, **options):
        verbose = options['verbose']
        
        self.stdout.write(self.style.SUCCESS('=' * 60))
        self.stdout.write('创建测试超时数据')
        self.stdout.write('=' * 60)
        
        now = timezone.localtime(timezone.now())
        today = now.date()
        
        # 获取测试用户
        users = []
        for i in range(1, 4):
            username = f'test{i}'
            try:
                user = User.objects.get(username=username)
                users.append(user)
                if verbose:
                    self.stdout.write(f'✅ 找到用户: {username}')
            except User.DoesNotExist:
                self.stdout.write(self.style.ERROR(f'❌ 用户不存在: {username}'))
                return
        
        # 获取自习室
        studyroom = StudyRoom.objects.filter(name='测试自习室').first()
        if not studyroom:
            studyroom = StudyRoom.objects.first()
        
        if not studyroom:
            self.stdout.write(self.style.ERROR('❌ 没有找到自习室'))
            return
        
        if verbose:
            self.stdout.write(f'✅ 使用自习室: {studyroom.name}')
        
        # 获取座位
        seats = list(Seat.objects.filter(study_room=studyroom))
        if len(seats) == 0:
            self.stdout.write(self.style.ERROR('❌ 没有座位'))
            return
        
        if verbose and len(seats) < 3:
            self.stdout.write(f'⚠️ 只有 {len(seats)} 个座位，将重复使用')
        
        created_count = 0
        
        # 1. 删除现有的测试数据
        if verbose:
            self.stdout.write('\n--- 清理现有测试数据 ---')
        
        deleted = Booking.objects.filter(
            user__in=users,
            booking_date=today
        ).delete()
        
        if verbose:
            self.stdout.write(f'✅ 已清理 {deleted[0]} 条旧数据')
        
        # 2. 预约未到数据（test1）
        if verbose:
            self.stdout.write('\n--- 创建预约未到数据 (test1) ---')
        
        start_time = datetime.strptime("15:00:00", "%H:%M:%S").time()
        end_time = datetime.strptime("17:00:00", "%H:%M:%S").time()
        
        seat1 = seats[0]
        Booking.objects.create(
            user=users[0],
            seat=seat1,
            study_room=studyroom,
            booking_date=today,
            start_time=start_time,
            end_time=end_time,
            status='reserved',
            check_in_time=None
        )
        created_count += 1
        if verbose:
            self.stdout.write(f'✅ test1 预约座位 {seat1.seat_number} 15:00-17:00 (未签到)')
        
        # 3. 超时未签退数据（test2）
        if verbose:
            self.stdout.write('\n--- 创建超时未签退数据 (test2) ---')
        
        start_time2 = datetime.strptime("13:00:00", "%H:%M:%S").time()
        end_time2 = datetime.strptime("15:00:00", "%H:%M:%S").time()
        
        seat2 = seats[0] if len(seats) == 1 else seats[1]
        Booking.objects.create(
            user=users[1],
            seat=seat2,
            study_room=studyroom,
            booking_date=today,
            start_time=start_time2,
            end_time=end_time2,
            status='in_use',
            check_in_time=now - timedelta(hours=2)
        )
        created_count += 1
        if verbose:
            self.stdout.write(f'✅ test2 预约座位 {seat2.seat_number} 13:00-15:00 (已签到未签退)')
        
        # 4. 暂离超时数据（test3）
        if verbose:
            self.stdout.write('\n--- 创建暂离超时数据 (test3) ---')
        
        start_time3 = datetime.strptime("14:00:00", "%H:%M:%S").time()
        end_time3 = datetime.strptime("16:00:00", "%H:%M:%S").time()
        temp_leave_time = now - timedelta(minutes=31)
        
        seat3 = seats[0] if len(seats) == 1 else seats[2] if len(seats) > 2 else seats[0]
        Booking.objects.create(
            user=users[2],
            seat=seat3,
            study_room=studyroom,
            booking_date=today,
            start_time=start_time3,
            end_time=end_time3,
            status='temp_leave',
            temp_leave_time=temp_leave_time,
            check_in_time=now - timedelta(hours=1)
        )
        created_count += 1
        if verbose:
            self.stdout.write(f'✅ test3 预约座位 {seat3.seat_number} 14:00-16:00 (暂离31分钟)')
        
        # 输出结果
        self.stdout.write(self.style.SUCCESS('\n' + '=' * 60))
        self.stdout.write(f'✅ 测试数据创建完成！共创建 {created_count} 条')
        self.stdout.write('=' * 60)
        
        if verbose:
            self.stdout.write('\n数据详情:')
            self.stdout.write(f'  test1: 座位{seat1.seat_number} 15:00-17:00 - 预约未到')
            self.stdout.write(f'  test2: 座位{seat2.seat_number} 13:00-15:00 - 超时未签退')
            self.stdout.write(f'  test3: 座位{seat3.seat_number} 14:00-16:00 - 暂离超时')
        
        self.stdout.write('\n现在运行定时任务:')
        self.stdout.write('  python manage.py handle_timeout_bookings --verbose')