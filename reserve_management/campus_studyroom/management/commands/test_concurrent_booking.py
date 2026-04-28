import threading
import time
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import datetime, timedelta
from campus_studyroom.models import StudyRoom, Seat, Booking, UserProfile
from django.db import transaction


class Command(BaseCommand):
    help = '并发预约测试 - 模拟多人同时预约同一座位'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('=' * 60))
        self.stdout.write(self.style.SUCCESS('并发预约测试（模拟生产环境）'))
        self.stdout.write(self.style.SUCCESS('=' * 60))
        
        # 1. 创建测试用户
        test_users = []
        for i in range(1, 4):
            user, created = User.objects.get_or_create(
                username=f'test{i}',
                defaults={'email': f'test{i}@example.com'}
            )
            if created:
                user.set_password('test123')
                user.save()
                self.stdout.write(f'✓ 创建用户: test{i} (密码: test123)')
                
                UserProfile.objects.get_or_create(
                    user=user,
                    defaults={
                        'real_name': f'测试用户{i}',
                        'student_id': f'2024000{i}',
                        'phone': f'1380000000{i}',
                        'role': 'student'
                    }
                )
            else:
                self.stdout.write(f'✓ 使用已有用户: test{i}')
            test_users.append(user)
        
        # 2. 获取或创建自习室
        studyroom, _ = StudyRoom.objects.get_or_create(
            name='测试自习室',
            defaults={
                'location': '测试楼101',
                'open_time': datetime.strptime('08:00', '%H:%M').time(),
                'close_time': datetime.strptime('22:00', '%H:%M').time(),
                'is_active': True
            }
        )
        
        # 3. 获取或创建座位
        seat, _ = Seat.objects.get_or_create(
            study_room=studyroom,
            seat_number='T01',
            defaults={'row': 1, 'column': 1, 'status': 'available'}
        )
        
        self.stdout.write(f'\n测试座位: {studyroom.name} - 座位{seat.seat_number}')
        
        # 测试日期（明天）
        test_date = timezone.now().date() + timedelta(days=1)
        start_time = datetime.strptime('15:00', '%H:%M').time()
        end_time = datetime.strptime('17:00', '%H:%M').time()
        self.stdout.write(f'测试时间段: {test_date} 15:00-17:00')
        
        # 先确保座位可用
        seat.status = 'available'
        seat.save()
        
        # 清除该时间段已有的预约
        Booking.objects.filter(
            seat=seat,
            booking_date=test_date,
            start_time=start_time,
            end_time=end_time
        ).delete()
        
        # 记录预约结果
        booking_results = []
        lock = threading.Lock()
        
        def book_seat(user, user_index):
            """模拟用户预约座位（完全模拟生产环境）"""
            try:
                # 使用事务和行锁（与生产环境完全一致）
                with transaction.atomic():
                    # 锁定座位行（关键！）
                    seat_locked = Seat.objects.select_for_update().get(id=seat.id)
                    
                    # 检查座位状态
                    if seat_locked.status == 'maintenance':
                        with lock:
                            booking_results.append({
                                'user': user.username,
                                'success': False,
                                'reason': '座位维修中'
                            })
                        return
                    
                    # 检查该时间段是否已被预约
                    existing = Booking.objects.filter(
                        seat=seat_locked,
                        booking_date=test_date,
                        status__in=['reserved', 'in_use', 'temp_leave'],
                        start_time__lt=end_time,
                        end_time__gt=start_time
                    ).exists()
                    
                    if existing:
                        with lock:
                            booking_results.append({
                                'user': user.username,
                                'success': False,
                                'reason': '该时间段已被预约'
                            })
                        return
                    
                    # 创建预约
                    booking = Booking.objects.create(
                        user=user,
                        seat=seat_locked,
                        study_room=studyroom,
                        booking_date=test_date,
                        start_time=start_time,
                        end_time=end_time,
                        status='reserved'
                    )
                    
                    # 更新座位状态
                    seat_locked.status = 'reserved'
                    seat_locked.save()
                    
                    with lock:
                        booking_results.append({
                            'user': user.username,
                            'success': True,
                            'reason': '预约成功',
                            'booking_id': booking.id
                        })
                        
            except Exception as e:
                with lock:
                    booking_results.append({
                        'user': user.username,
                        'success': False,
                        'reason': f'错误: {str(e)[:50]}'
                    })
        
        # 同时启动多个线程模拟并发预约
        self.stdout.write('\n启动3个线程同时预约同一座位...')
        threads = []
        start_time_all = time.time()
        
        for user in test_users:
            t = threading.Thread(target=book_seat, args=(user, 0))
            threads.append(t)
            t.start()
        
        for t in threads:
            t.join()
        
        elapsed_time = time.time() - start_time_all
        
        # 输出结果
        self.stdout.write(self.style.SUCCESS('\n' + '=' * 60))
        self.stdout.write('预约结果:')
        self.stdout.write('=' * 60)
        
        success_count = 0
        for result in booking_results:
            status = '✅ 成功' if result['success'] else '❌ 失败'
            self.stdout.write(f'{result["user"]}: {status} - {result["reason"]}')
            if result['success']:
                success_count += 1
        
        self.stdout.write(self.style.SUCCESS(f'\n最终结果: {success_count} 人预约成功'))
        self.stdout.write(f'总耗时: {elapsed_time:.3f}秒')
        
        # 验证数据库中的预约数量
        actual_bookings = Booking.objects.filter(
            seat=seat,
            booking_date=test_date,
            start_time=start_time,
            end_time=end_time
        ).count()
        
        self.stdout.write(f'\n数据库中实际预约数: {actual_bookings}')
        
        if success_count == 1 and actual_bookings == 1:
            self.stdout.write(self.style.SUCCESS('✅ 并发测试通过！只有1人预约成功'))
            for result in booking_results:
                if result['success']:
                    self.stdout.write(f'  成功者: {result["user"]}')
        else:
            self.stdout.write(self.style.ERROR(f'❌ 并发测试失败！期望1人成功，实际{success_count}人成功'))
        
        # 查看所有预约
        self.stdout.write(self.style.SUCCESS('\n' + '=' * 60))
        self.stdout.write('该时间段的所有预约:')
        self.stdout.write('=' * 60)
        
        bookings = Booking.objects.filter(
            seat=seat,
            booking_date=test_date,
            start_time=start_time,
            end_time=end_time
        )
        for b in bookings:
            self.stdout.write(f'  {b.user.username} - {b.start_time}-{b.end_time} - 状态: {b.status}')
        
        # 重置座位状态
        seat.status = 'available'
        seat.save()
        self.stdout.write(f'\n座位状态已重置为 available')
        
        self.stdout.write(self.style.SUCCESS('\n✅ 并发测试完成！'))