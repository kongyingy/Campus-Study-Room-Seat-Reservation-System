from django.test import TestCase
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import datetime, timedelta
from campus_studyroom.models import StudyRoom, Seat, Booking, UserProfile

class CreateTestBookingsTest(TestCase):
    """创建测试预约数据的测试类"""
    
    def setUp(self):
        """设置测试数据"""
        self.studyroom = StudyRoom.objects.create(
            name='测试自习室',
            location='A栋101',
            open_time=datetime.strptime('08:00', '%H:%M').time(),
            close_time=datetime.strptime('22:00', '%H:%M').time()
        )
        
        self.seats = []
        for row in range(1, 5):
            for col in range(1, 9):
                seat = Seat.objects.create(
                    study_room=self.studyroom,
                    seat_number=f"{row}{col}",
                    row=row,
                    column=col,
                    status='available'
                )
                self.seats.append(seat)
        
        self.users = []
        user_data = [
            ('testuser1', 'test1@example.com', 'password123', 'student', 7),
            ('testuser2', 'test2@example.com', 'password123', 'volunteer', 14),
            ('testuser3', 'test3@example.com', 'password123', 'student', 7),
        ]
        
        for username, email, password, role, advance_days in user_data:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    'email': email,
                }
            )
            if created:
                user.set_password(password)
                user.save()
            
            profile, profile_created = UserProfile.objects.get_or_create(
                user=user,
                defaults={
                    'role': role,
                    'advance_booking_days': advance_days,
                    'student_id': f'2024000{username[-1]}',
                    'phone': f'1380000000{username[-1]}'
                }
            )
            
            if not profile_created:
                if profile.role != role:
                    profile.role = role
                if profile.advance_booking_days != advance_days:
                    profile.advance_booking_days = advance_days
                profile.save()
            
            self.users.append(user)
    
    def test_create_test_bookings(self):
        """测试创建测试预约数据"""
        today = timezone.now().date()
        bookings_created = 0
        
        time_slots = [
            ('09:00', '11:00'),
            ('14:00', '16:00'),
            ('18:00', '20:00'),
        ]
        
        for date_offset in range(3):
            booking_date = today + timedelta(days=date_offset)
            
            for i, seat in enumerate(self.seats[:10]):
                slot_index = (i + date_offset) % len(time_slots)
                start_str, end_str = time_slots[slot_index]
                start_time = datetime.strptime(start_str, '%H:%M').time()
                end_time = datetime.strptime(end_str, '%H:%M').time()
                
                user = self.users[i % len(self.users)]
                
                booking, created = Booking.objects.get_or_create(
                    seat=seat,
                    booking_date=booking_date,
                    start_time=start_time,
                    end_time=end_time,
                    defaults={
                        'user': user,
                        'study_room': self.studyroom,
                        'status': 'reserved'
                    }
                )
                if created:
                    bookings_created += 1
        
        expected_count = 10 * 3 
        self.assertEqual(bookings_created, expected_count)
        self.assertEqual(Booking.objects.count(), expected_count)
        
        self.assertEqual(Booking.objects.filter(booking_date=today).count(), 10)
        self.assertEqual(Booking.objects.filter(booking_date=today + timedelta(days=1)).count(), 10)
        self.assertEqual(Booking.objects.filter(booking_date=today + timedelta(days=2)).count(), 10)
        
        print(f"\n=== 测试预约数据创建成功 ===")
        print(f"创建预约总数: {bookings_created}")
        print(f"今天({today})的预约: {Booking.objects.filter(booking_date=today).count()}")
        print(f"明天({today + timedelta(days=1)})的预约: {Booking.objects.filter(booking_date=today + timedelta(days=1)).count()}")
        print(f"后天({today + timedelta(days=2)})的预约: {Booking.objects.filter(booking_date=today + timedelta(days=2)).count()}")
    
    def test_booking_conflict(self):
        """测试预约冲突检测"""
        today = timezone.now().date()
        
        seat = self.seats[0]
        start_time = datetime.strptime('09:00', '%H:%M').time()
        end_time = datetime.strptime('11:00', '%H:%M').time()
        
        booking1, created = Booking.objects.get_or_create(
            seat=seat,
            booking_date=today,
            start_time=start_time,
            end_time=end_time,
            defaults={
                'user': self.users[0],
                'study_room': self.studyroom,
                'status': 'reserved'
            }
        )
        
        booking2_exists = Booking.objects.filter(
            seat=seat,
            booking_date=today,
            status__in=['reserved', 'in_use', 'temp_leave'],
            start_time__lt=end_time,
            end_time__gt=start_time
        ).exists()
        
        self.assertTrue(booking2_exists) 
        
        start_time2 = datetime.strptime('14:00', '%H:%M').time()
        end_time2 = datetime.strptime('16:00', '%H:%M').time()
        
        booking3_exists = Booking.objects.filter(
            seat=seat,
            booking_date=today,
            status__in=['reserved', 'in_use', 'temp_leave'],
            start_time__lt=end_time2,
            end_time__gt=start_time2
        ).exists()
        
        self.assertFalse(booking3_exists)  
        
        print(f"\n=== 预约冲突测试通过 ===")
        print(f"同一时间段冲突检测: {booking2_exists} (应该为 True)")
        print(f"不同时间段冲突检测: {booking3_exists} (应该为 False)")
    
    def test_user_role_booking_limit(self):
        """测试用户角色预约限制"""
        today = timezone.now().date()
        
        student_user = User.objects.get(username='testuser1')
        volunteer_user = User.objects.get(username='testuser2')
        
        student_profile = UserProfile.objects.get(user=student_user)
        volunteer_profile = UserProfile.objects.get(user=volunteer_user)
        
        self.assertEqual(student_profile.role, 'student')
        self.assertEqual(student_profile.advance_booking_days, 7)
        self.assertEqual(volunteer_profile.role, 'volunteer')
        self.assertEqual(volunteer_profile.advance_booking_days, 14)
        
        student_max = today + timedelta(days=student_profile.advance_booking_days)
        volunteer_max = today + timedelta(days=volunteer_profile.advance_booking_days)
        
        print(f"\n=== 角色权限测试 ===")
        print(f"学生最大预约日期: {student_max}")
        print(f"志愿者最大预约日期: {volunteer_max}")
        
        self.assertGreater(volunteer_max, student_max)
    
    def test_multiple_users_same_seat(self):
        """测试不同用户预约同一座位不同时间段"""
        today = timezone.now().date()
        seat = self.seats[0]
        
        booking1, created1 = Booking.objects.get_or_create(
            seat=seat,
            booking_date=today,
            start_time=datetime.strptime('09:00', '%H:%M').time(),
            end_time=datetime.strptime('11:00', '%H:%M').time(),
            defaults={
                'user': self.users[0],
                'study_room': self.studyroom,
                'status': 'reserved'
            }
        )
        
        booking2, created2 = Booking.objects.get_or_create(
            seat=seat,
            booking_date=today,
            start_time=datetime.strptime('14:00', '%H:%M').time(),
            end_time=datetime.strptime('16:00', '%H:%M').time(),
            defaults={
                'user': self.users[1],
                'study_room': self.studyroom,
                'status': 'reserved'
            }
        )
        
        self.assertTrue(created1 or Booking.objects.filter(id=booking1.id).exists())
        self.assertTrue(created2 or Booking.objects.filter(id=booking2.id).exists())
        
        conflict_exists = Booking.objects.filter(
            seat=seat,
            booking_date=today,
            status__in=['reserved', 'in_use', 'temp_leave'],
            start_time__lt=datetime.strptime('11:00', '%H:%M').time(),
            end_time__gt=datetime.strptime('09:00', '%H:%M').time()
        ).exists()
        self.assertTrue(conflict_exists)
        
        print(f"\n=== 多用户同座位测试 ===")
        print(f"用户1预约上午时段: 成功")
        print(f"用户2预约下午时段: 成功")
        print(f"同一座位不同时间段可以分别预约")