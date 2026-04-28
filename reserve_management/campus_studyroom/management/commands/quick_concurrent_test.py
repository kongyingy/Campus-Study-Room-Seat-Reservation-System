from django.core.management.base import BaseCommand
from django.test import Client
from django.contrib.auth.models import User
from datetime import datetime, timedelta
import time
from campus_studyroom.models import StudyRoom, Seat, Booking


class Command(BaseCommand):
    help = '串行预约测试 - 模拟用户依次预约'

    def add_arguments(self, parser):
        parser.add_argument('--seat_number', type=str, default=None, help='座位编号 (如 11)')
        parser.add_argument('--seat_id', type=int, default=None, help='座位ID')
        parser.add_argument('--studyroom', type=int, default=1, help='自习室ID')
        parser.add_argument('--users', type=int, default=3, help='测试用户数量')

    def handle(self, *args, **options):
        seat_number = options['seat_number']
        seat_id = options['seat_id']
        studyroom_id = options['studyroom']
        user_count = options['users']
        
        test_date = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
        start_time = "10:00"
        end_time = "12:00"
        
        self.stdout.write(self.style.SUCCESS('=' * 60))
        self.stdout.write(self.style.SUCCESS('串行预约测试（模拟用户依次预约）'))
        self.stdout.write(self.style.SUCCESS('=' * 60))
        
        # 获取测试用户
        users = []
        for i in range(1, user_count + 1):
            try:
                user = User.objects.get(username=f'test{i}')
                users.append((f'test{i}', 'test123'))
            except User.DoesNotExist:
                self.stdout.write(self.style.WARNING(f'用户 test{i} 不存在，跳过'))
        
        if not users:
            self.stdout.write(self.style.ERROR('没有找到测试用户'))
            return
        
        # 获取座位
        seat = None
        if seat_id:
            try:
                seat = Seat.objects.get(id=seat_id)
            except Seat.DoesNotExist:
                self.stdout.write(self.style.ERROR(f'座位ID {seat_id} 不存在'))
                return
        
        if seat_number:
            try:
                seat = Seat.objects.get(seat_number=seat_number, study_room_id=studyroom_id)
                self.stdout.write(f'使用座位编号: {seat_number} (ID: {seat.id})')
            except Seat.DoesNotExist:
                self.stdout.write(self.style.ERROR(f'座位编号 {seat_number} 不存在'))
                # 显示可用座位
                available_seats = Seat.objects.filter(study_room_id=studyroom_id)[:10]
                for s in available_seats:
                    self.stdout.write(f'  {s.seat_number} (ID: {s.id})')
                return
        
        if not seat:
            seat = Seat.objects.filter(study_room_id=studyroom_id).first()
            if not seat:
                self.stdout.write(self.style.ERROR('没有找到座位'))
                return
        
        self.stdout.write(f'\n测试用户: {[u[0] for u in users]}')
        self.stdout.write(f'测试座位: {seat.seat_number} (ID: {seat.id})')
        self.stdout.write(f'测试时间: {test_date} {start_time}-{end_time}')
        self.stdout.write('-' * 60)
        
        # 清除该时间段已有预约
        Booking.objects.filter(
            seat=seat,
            booking_date=test_date,
            start_time=start_time,
            end_time=end_time
        ).delete()
        
        # 重置座位状态
        seat.status = 'available'
        seat.save()
        self.stdout.write('✓ 已清除该时间段已有预约\n')
        
        # 串行预约测试
        results = []
        
        for idx, (username, password) in enumerate(users):
            self.stdout.write(f'用户 {username} 尝试预约...')
            
            client = Client(SERVER_NAME='localhost')
            client.login(username=username, password=password)
            
            # 获取座位选择页面
            select_url = f'/studyroom/{seat.study_room.id}/select-seat/?date={test_date}&start={start_time}&end={end_time}'
            client.get(select_url)
            
            # 提交预约
            book_url = f'/seat/{seat.id}/book/'
            response = client.post(book_url, {
                'booking_date': test_date,
                'start_time': start_time,
                'end_time': end_time,
                'notes': ''
            }, follow=True)
            
            response_content = response.content.decode('utf-8')
            
            if '成功预约' in response_content:
                results.append({'user': username, 'success': True, 'order': idx + 1})
                self.stdout.write(f'  ✅ {username} 预约成功！')
            else:
                results.append({'user': username, 'success': False, 'order': idx + 1})
                self.stdout.write(f'  ❌ {username} 预约失败（该时间段已被预约）')
            
            time.sleep(0.5)  # 模拟用户操作间隔
        
        # 输出结果
        self.stdout.write(self.style.SUCCESS('\n' + '=' * 60))
        self.stdout.write('预约结果:')
        self.stdout.write('=' * 60)
        
        success = sum(1 for r in results if r['success'])
        for r in results:
            status = '✅ 成功' if r['success'] else '❌ 失败'
            self.stdout.write(f'第{r["order"]}位: {r["user"]}: {status}')
        
        self.stdout.write(f'\n最终结果: {success} 人成功')
        
        # 验证数据库
        actual = Booking.objects.filter(
            seat=seat,
            booking_date=test_date,
            start_time=start_time,
            end_time=end_time
        ).count()
        self.stdout.write(f'数据库中实际预约数: {actual}')
        
        if success == 1 and actual == 1:
            self.stdout.write(self.style.SUCCESS('✅ 逻辑正确！只有第1人预约成功，后续用户无法预约'))
        elif success > 1:
            self.stdout.write(self.style.ERROR('❌ 逻辑错误！多人同时预约成功，需要添加 select_for_update() 锁'))
        else:
            self.stdout.write(self.style.ERROR('❌ 逻辑错误！无人预约成功'))
        
        self.stdout.write(self.style.SUCCESS('\n✅ 测试完成！'))