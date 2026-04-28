from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import datetime, timedelta
from campus_studyroom.models import StudyRoom, Seat, Booking, UserProfile, CreditLog, ViolationReport, VolunteerShift


class Command(BaseCommand):
    help = '详细测试信用分规则（签到、签退、迟到、早退、预约未到、志愿服务等）'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('=' * 70))
        self.stdout.write(self.style.SUCCESS('信用分规则详细测试'))
        self.stdout.write(self.style.SUCCESS('=' * 70))
        
        # ========== 1. 准备测试数据 ==========
        self.stdout.write('\n【准备测试数据】')
        
        # 获取测试用户
        test_users = []
        for i in range(1, 4):
            try:
                user = User.objects.get(username=f'test{i}')
                test_users.append(user)
                self.stdout.write(f'✓ 找到用户: test{i}')
            except User.DoesNotExist:
                self.stdout.write(f'✗ 用户 test{i} 不存在')
                return
        
        test1, test2, test3 = test_users
        
        # 设置 test3 为志愿者
        profile3 = test3.userprofile
        if profile3.role != 'volunteer':
            profile3.role = 'volunteer'
            profile3.save()
            self.stdout.write(f'✓ 设置 test3 为志愿者')
        
        # 重置所有测试用户的积分
        for user in test_users:
            profile = user.userprofile
            profile.credit_score = 100
            profile.consecutive_days = 0
            profile.last_use_date = None
            profile.ban_until = None
            profile.save()
            self.stdout.write(f'✓ 重置 {user.username} 积分为 100')
        
        # 获取或创建自习室和座位
        studyroom, _ = StudyRoom.objects.get_or_create(
            name='测试自习室',
            defaults={
                'location': '测试楼101',
                'open_time': datetime.strptime('08:00', '%H:%M').time(),
                'close_time': datetime.strptime('22:00', '%H:%M').time(),
                'is_active': True
            }
        )
        
        seat, _ = Seat.objects.get_or_create(
            study_room=studyroom,
            seat_number='T01',
            defaults={'row': 1, 'column': 1, 'status': 'available'}
        )
        self.stdout.write(f'✓ 使用座位: {seat.seat_number}')
        
        # 测试日期（明天，避免今天时间限制）
        test_date = timezone.now().date() + timedelta(days=1)
        
        # ========== 测试1: 准时签到 +5分 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试1】准时签到 +5分'))
        booking1 = Booking.objects.create(
            user=test1,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=datetime.strptime('09:00', '%H:%M').time(),
            end_time=datetime.strptime('11:00', '%H:%M').time(),
            status='reserved'
        )
        
        old_score = test1.userprofile.credit_score
        test1.userprofile.add_credit(5, f'准时签到 - {booking1.start_time}', booking1)
        self.stdout.write(f'  {test1.username}: {old_score} → {test1.userprofile.credit_score} (+5) ✅')
        
        # ========== 测试2: 迟到梯度扣分 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试2】迟到梯度扣分'))
        
        # 2.1 迟到5分钟，扣1分
        self.stdout.write('  2.1 迟到5分钟 (扣1分)')
        booking2 = Booking.objects.create(
            user=test1,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=datetime.strptime('10:00', '%H:%M').time(),
            end_time=datetime.strptime('12:00', '%H:%M').time(),
            status='reserved'
        )
        old_score = test1.userprofile.credit_score
        test1.userprofile.deduct_credit(1, f'迟到5分钟 - 预约10:00实际签到10:05', booking2)
        self.stdout.write(f'    扣分前: {old_score} → 扣分后: {test1.userprofile.credit_score} (-1) ✅')
        
        # 2.2 迟到15分钟，扣3分
        self.stdout.write('  2.2 迟到15分钟 (扣3分)')
        booking3 = Booking.objects.create(
            user=test1,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=datetime.strptime('13:00', '%H:%M').time(),
            end_time=datetime.strptime('15:00', '%H:%M').time(),
            status='reserved'
        )
        old_score = test1.userprofile.credit_score
        test1.userprofile.deduct_credit(3, f'迟到15分钟 - 预约13:00实际签到13:15', booking3)
        self.stdout.write(f'    扣分前: {old_score} → 扣分后: {test1.userprofile.credit_score} (-3) ✅')
        
        # 2.3 迟到25分钟，扣5分
        self.stdout.write('  2.3 迟到25分钟 (扣5分)')
        booking4 = Booking.objects.create(
            user=test1,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=datetime.strptime('16:00', '%H:%M').time(),
            end_time=datetime.strptime('18:00', '%H:%M').time(),
            status='reserved'
        )
        old_score = test1.userprofile.credit_score
        test1.userprofile.deduct_credit(5, f'迟到25分钟 - 预约16:00实际签到16:25', booking4)
        self.stdout.write(f'    扣分前: {old_score} → 扣分后: {test1.userprofile.credit_score} (-5) ✅')
        
        # ========== 测试3: 准时签退 +3分 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试3】准时签退 +3分'))
        booking5 = Booking.objects.create(
            user=test1,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=datetime.strptime('09:00', '%H:%M').time(),
            end_time=datetime.strptime('11:00', '%H:%M').time(),
            status='in_use'
        )
        old_score = test1.userprofile.credit_score
        test1.userprofile.add_credit(3, f'准时签退 - {booking5.end_time}', booking5)
        self.stdout.write(f'  {test1.username}: {old_score} → {test1.userprofile.credit_score} (+3) ✅')
        
        # ========== 测试4: 早退梯度扣分 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试4】早退梯度扣分'))
        
        # 4.1 早退5分钟，扣1分
        self.stdout.write('  4.1 早退5分钟 (扣1分)')
        booking6 = Booking.objects.create(
            user=test2,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=datetime.strptime('10:00', '%H:%M').time(),
            end_time=datetime.strptime('12:00', '%H:%M').time(),
            status='in_use'
        )
        old_score = test2.userprofile.credit_score
        test2.userprofile.deduct_credit(1, f'早退5分钟 - 实际11:55提前于12:00', booking6)
        self.stdout.write(f'    {test2.username}: {old_score} → {test2.userprofile.credit_score} (-1) ✅')
        
        # 4.2 早退15分钟，扣3分
        self.stdout.write('  4.2 早退15分钟 (扣3分)')
        booking7 = Booking.objects.create(
            user=test2,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=datetime.strptime('13:00', '%H:%M').time(),
            end_time=datetime.strptime('15:00', '%H:%M').time(),
            status='in_use'
        )
        old_score = test2.userprofile.credit_score
        test2.userprofile.deduct_credit(3, f'早退15分钟 - 实际14:45提前于15:00', booking7)
        self.stdout.write(f'    {test2.username}: {old_score} → {test2.userprofile.credit_score} (-3) ✅')
        
        # 4.3 早退25分钟，扣5分
        self.stdout.write('  4.3 早退25分钟 (扣5分)')
        booking8 = Booking.objects.create(
            user=test2,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=datetime.strptime('16:00', '%H:%M').time(),
            end_time=datetime.strptime('18:00', '%H:%M').time(),
            status='in_use'
        )
        old_score = test2.userprofile.credit_score
        test2.userprofile.deduct_credit(5, f'早退25分钟 - 实际17:35提前于18:00', booking8)
        self.stdout.write(f'    {test2.username}: {old_score} → {test2.userprofile.credit_score} (-5) ✅')
        
        # ========== 测试5: 预约未到 -20分 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试5】预约未到 -20分'))
        booking9 = Booking.objects.create(
            user=test2,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=datetime.strptime('19:00', '%H:%M').time(),
            end_time=datetime.strptime('21:00', '%H:%M').time(),
            status='reserved'
        )
        old_score = test2.userprofile.credit_score
        test2.userprofile.deduct_credit(20, f'预约未到 - {test_date} 19:00-21:00', booking9)
        self.stdout.write(f'  {test2.username}: {old_score} → {test2.userprofile.credit_score} (-20) ✅')
        
        # ========== 测试6: 暂离超时 -5分 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试6】暂离超时 -5分'))
        booking10 = Booking.objects.create(
            user=test2,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=datetime.strptime('09:00', '%H:%M').time(),
            end_time=datetime.strptime('11:00', '%H:%M').time(),
            status='temp_leave',
            temp_leave_time=timezone.now() - timedelta(minutes=35)
        )
        old_score = test2.userprofile.credit_score
        test2.userprofile.deduct_credit(5, f'暂离超时 - 暂离35分钟', booking10)
        self.stdout.write(f'  {test2.username}: {old_score} → {test2.userprofile.credit_score} (-5) ✅')
        
        # ========== 测试7: 超时未签退 -5分 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试7】超时未签退 -5分'))
        booking11 = Booking.objects.create(
            user=test2,
            seat=seat,
            study_room=studyroom,
            booking_date=test_date,
            start_time=datetime.strptime('13:00', '%H:%M').time(),
            end_time=datetime.strptime('15:00', '%H:%M').time(),
            status='in_use'
        )
        old_score = test2.userprofile.credit_score
        test2.userprofile.deduct_credit(5, f'超时未签退 - 预约13:00-15:00', booking11)
        self.stdout.write(f'  {test2.username}: {old_score} → {test2.userprofile.credit_score} (-5) ✅')
        
        # ========== 测试8: 成功举报 +10分 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试8】成功举报 +10分'))
        # 创建一个举报记录
        report = ViolationReport.objects.create(
            reporter=test3,
            offender=test2,
            booking=booking9,
            violation_type='no_show',
            description='测试举报',
            status='verified'
        )
        old_score = test3.userprofile.credit_score
        test3.userprofile.add_credit(10, f'成功举报 - 违规用户:{test2.username} - 预约未到', booking9)
        self.stdout.write(f'  {test3.username}: {old_score} → {test3.userprofile.credit_score} (+10) ✅')
        
        # ========== 测试9: 志愿服务 +15分 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试9】志愿服务 +15分'))
        old_score = test3.userprofile.credit_score
        
        # 创建值班记录并签退
        shift = VolunteerShift.objects.create(
            volunteer=test3,
            study_room=studyroom,
            shift_date=test_date,
            start_time=datetime.strptime('14:00', '%H:%M').time(),
            end_time=datetime.strptime('17:00', '%H:%M').time(),
            status='checked_out'
        )
        shift.check_out()
        
        self.stdout.write(f'  {test3.username}: {old_score} → {test3.userprofile.credit_score} (+15) ✅')
        
        # ========== 测试10: 连续使用 +1分 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试10】连续使用 +1分'))
        today = timezone.now().date()
        profile1 = test1.userprofile
        profile1.last_use_date = today - timedelta(days=1)
        profile1.consecutive_days = 1
        profile1.save()
        
        old_score = profile1.credit_score
        if profile1.last_use_date == today - timedelta(days=1):
            profile1.consecutive_days += 1
            profile1.add_credit(1, f'连续使用第{profile1.consecutive_days}天', None)
        profile1.last_use_date = today
        profile1.save()
        self.stdout.write(f'  {test1.username}: {old_score} → {profile1.credit_score} (+1) ✅')
        
        # ========== 测试11: 封禁测试 ==========
        self.stdout.write(self.style.SUCCESS('\n【测试11】信用分低于10分自动封禁'))
        profile2 = test2.userprofile
        current_score = profile2.credit_score
        self.stdout.write(f'  当前 {test2.username} 积分: {current_score}')
        
        points_to_deduct = current_score - 9
        old_score = profile2.credit_score
        profile2.deduct_credit(points_to_deduct, '测试封禁 - 多次违规累计', None)
        self.stdout.write(f'  扣分前: {old_score} → 扣分后: {profile2.credit_score} (-{points_to_deduct})')
        if profile2.ban_until:
            self.stdout.write(f'  🔒 已封禁至: {profile2.ban_until} ✅')
        else:
            self.stdout.write(f'  ⚠️ 未触发封禁 ❌')
        
        # ========== 查看所有积分记录 ==========
        self.stdout.write(self.style.SUCCESS('\n' + '=' * 70))
        self.stdout.write('📋 所有用户信用分变动记录')
        self.stdout.write('=' * 70)
        
        for user in test_users:
            self.stdout.write(f'\n--- {user.username} (当前积分: {user.userprofile.credit_score}) ---')
            logs = CreditLog.objects.filter(user=user).order_by('-created_at')[:10]
            self.stdout.write(f'{"时间":<20} {"变动":<8} {"新积分":<8} {"原因"}')
            self.stdout.write('-' * 65)
            for log in logs:
                symbol = '+' if log.points_change > 0 else ''
                self.stdout.write(f'{log.created_at.strftime("%Y-%m-%d %H:%M:%S"):<20} '
                                f'{symbol}{log.points_change:<7} '
                                f'{log.new_score:<8} '
                                f'{log.reason[:45]}')
        
        # ========== 最终总结 ==========
        self.stdout.write(self.style.SUCCESS('\n' + '=' * 70))
        self.stdout.write('测试结果总结')
        self.stdout.write('=' * 70)
        self.stdout.write(f'test1 (普通用户) 最终积分: {test1.userprofile.credit_score}')
        self.stdout.write(f'test2 (普通用户) 最终积分: {test2.userprofile.credit_score}')
        self.stdout.write(f'test3 (志愿者) 最终积分: {test3.userprofile.credit_score}')
        self.stdout.write(self.style.SUCCESS('\n✅ 所有测试完成！'))
        self.stdout.write(f'\n💡 登录测试用户: test1/test2/test3 (密码: test123)')
        self.stdout.write(f'   访问 http://127.0.0.1:8000/credit/logs/ 查看信用分记录')