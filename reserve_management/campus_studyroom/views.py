# 基于 MIT 协议开源项目二次开发，本人独立完成预约选座、签到签退、举报处理、信用分管理等核心功能
from datetime import datetime, time, timedelta
from sqlite3 import IntegrityError
from django.utils import timezone
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.contrib import messages
from django.contrib.auth import login, authenticate, logout
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.generics import RetrieveAPIView, DestroyAPIView, CreateAPIView
from rest_framework.permissions import IsAdminUser, IsAuthenticated
from rest_framework.authentication import TokenAuthentication
from geopy.distance import geodesic
import logging
import random
from django.core.mail import send_mail
from .forms import UserRegistrationForm, UserProfileForm, StudyRoomForm
from .serializers import SeatSerializer, StudyRoomSerializer, UserProfileSerializer, UserSignupSerializer
from rest_framework import serializers
from .serializers import BookingSerializer
from django.db.models import Q, Count
from django.db.models import Max
from datetime import time
from django.shortcuts import render, get_object_or_404, redirect
from django.core.paginator import Paginator
from math import radians, sin, cos, sqrt, atan2
import math
from django.shortcuts import get_object_or_404
from django.http import JsonResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from django.views.decorators.http import require_http_methods
from django.core.exceptions import PermissionDenied
from django.template.loader import render_to_string
from django.db import transaction
from .models import (
    StudyRoom, Seat, UserProfile, Booking, ViolationReport, 
    CheckinRecord, VolunteerApplication, CreditLog, VolunteerShift  
)
logger = logging.getLogger(__name__)
from django.core.paginator import Paginator
from django.db.models import QuerySet
# 信用分规则配置
CREDIT_RULES = {
    'no_show': -10,           # 预约未到扣10分
    'late_checkin': -5,       # 迟到扣5分（但按梯度实际扣2/3/5分）
    'early_checkout': -3,     # 早退扣3分（但按梯度实际扣2/3/5分）
    'temp_leave_timeout': -3, # 暂离超时扣3分
    'checkout_timeout': -3,   # 超时未签退扣3分
    'damage': -20,            # 损坏公物扣20分
    'other': -5,              # 其他违规扣5分
    
    'successful_report': 5,   # 成功举报加5分
    'checkin_success': 5,     # 成功签到加5分
    'checkout_success': 3,    # 成功签退加3分
    'continuous_use': 1,      # 连续使用每天加1分
    'volunteer_service': 15,  # 志愿服务加15分
}

def role_required(allowed_roles=[]):
    """角色权限装饰器"""
    def decorator(view_func):
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('user_login')
            
            user_role = request.user.userprofile.role
            if user_role in allowed_roles:
                return view_func(request, *args, **kwargs)
            else:
                raise PermissionDenied("您没有权限访问此页面")
        return wrapper
    return decorator

def permission_required(permission_name):
    """具体权限装饰器"""
    def decorator(view_func):
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('user_login')
            
            if getattr(request.user.userprofile, permission_name, False):
                return view_func(request, *args, **kwargs)
            else:
                messages.error(request, '您没有权限执行此操作')
                return redirect('user_dashboard')
        return wrapper
    return decorator

# ==================== 普通视图函数（网页视图） ====================

def home(request):
    """首页"""
    context = {}
    
    try:
        total_studyrooms = StudyRoom.objects.filter(is_active=True).count()
        context['total_studyrooms'] = total_studyrooms
        
        available_seats = Seat.objects.filter(status='available').count()
        context['available_seats'] = available_seats
        
        today = timezone.now().date()
        today_bookings = Booking.objects.filter(booking_date=today).count()
        context['today_bookings'] = today_bookings
        # 统计活跃用户
        one_day_ago = timezone.now() - timedelta(days=1)
        active_users = User.objects.filter(last_login__gte=one_day_ago).count()
        context['active_users'] = active_users

        # 推荐自习室
        studyrooms_with_seats = []
        all_studyrooms = StudyRoom.objects.filter(is_active=True)
        
        for studyroom in all_studyrooms:
            available_count = studyroom.seats.filter(status='available').count()
            if available_count > 0:
                studyroom.available_seats_count = available_count
                studyrooms_with_seats.append(studyroom)
        
        studyrooms_with_seats.sort(key=lambda x: x.available_seats_count, reverse=True)
        context['recommended_studyrooms'] = studyrooms_with_seats[:3]
        
        if studyrooms_with_seats:
            context['first_studyroom_id'] = studyrooms_with_seats[0].id
        
    except Exception as e:
        logger.error(f"获取首页统计数据时出错: {e}")
        context.update({
            'total_studyrooms': 12,
            'available_seats': 156,
            'today_bookings': 356,
            'active_users': 248,
            'recommended_studyrooms': [],
            'first_studyroom_id': None
        })
    
    return render(request, 'campus_studyroom/home.html', context)

def user_login(request):
    """用户登录"""
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            login(request, user)
            
            try:
                profile = user.userprofile
                today = timezone.localtime(timezone.now()).date()

                # 更新连续登录天数
                if profile.last_login_date:
                    if profile.last_login_date == today - timedelta(days=1):
                        profile.consecutive_login_days += 1
                        profile.add_credit(
                            1, 
                            f'连续登录第{profile.consecutive_login_days}天', 
                            None
                        )
                        messages.success(
                            request, 
                            f'登录成功！连续登录{profile.consecutive_login_days}天，获得1信用分！'
                        )
                    elif profile.last_login_date != today:
                        profile.consecutive_login_days = 1
                else:
                    profile.consecutive_login_days = 1
                
                profile.last_login_date = today
                profile.save()
                
            except Exception as e:
                logger.error(f"更新连续登录天数时出错: {e}")
            
            messages.success(request, '登录成功！')
            return redirect('home')
        else:
            messages.error(request, '用户名或密码错误')
    
    return render(request, 'campus_studyroom/auth/login.html')

def user_logout(request):
    """用户退出"""
    logout(request)
    messages.success(request, '已成功退出')
    return redirect('home')

def user_register(request):
    """用户注册"""
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            student_id = form.cleaned_data.get('student_id')
            email = form.cleaned_data.get('email')
            
            if UserProfile.objects.filter(student_id=student_id).exists():
                messages.error(request, f'学号 {student_id} 已被注册，请使用其他学号')
                return render(request, 'campus_studyroom/auth/register.html', {'form': form})
            
            username = form.cleaned_data.get('username')
            if username and User.objects.filter(username=username).exists():
                messages.error(request, '该用户名已存在，请使用其他用户名')
                return render(request, 'campus_studyroom/auth/register.html', {'form': form})
            try:
                user = form.save()

                # 创建用户资料
                UserProfile.objects.create(
                    user=user,
                    role='student',
                    approved=True,
                    email=email,
                    student_id=student_id,
                    school=form.cleaned_data.get('school', ''),
                )
                
                messages.success(request, '注册成功！请登录。')
                return redirect('user_login')
                
            except IntegrityError as e:
                # 处理数据库唯一性冲突
                if 'student_id' in str(e):
                    messages.error(request, f'学号 {student_id} 已被注册')
                elif 'username' in str(e):
                    messages.error(request, '用户名已存在')
                else:
                    messages.error(request, f'注册失败：{str(e)}')
                return render(request, 'campus_studyroom/auth/register.html', {'form': form})
            except Exception as e:
                messages.error(request, f'注册失败：{str(e)}')
                return render(request, 'campus_studyroom/auth/register.html', {'form': form})
        else:
            return render(request, 'campus_studyroom/auth/register.html', {'form': form})
    else:
        form = UserRegistrationForm()
    
    return render(request, 'campus_studyroom/auth/register.html', {'form': form})

@login_required
def user_dashboard(request):
    """用户仪表板重定向"""
    return redirect('student_dashboard')

@login_required
def student_dashboard(request):
    """用户首页（学生、志愿者、管理员统一使用）"""
    profile = get_object_or_404(UserProfile, user=request.user)
    user_role = profile.role

    bookings = Booking.objects.filter(user=request.user).order_by('-created_at')[:10]

    # 预约统计
    total_bookings = Booking.objects.filter(user=request.user).count()
    active_bookings = Booking.objects.filter(user=request.user, status='in_use').count()
    upcoming_bookings = Booking.objects.filter(user=request.user, status='reserved').count()
    completed_bookings = Booking.objects.filter(user=request.user, status='completed').count()
    
    today = timezone.now().date()
    today_bookings = Booking.objects.filter(
        user=request.user,
        booking_date=today
    ).order_by('start_time')

    # 今日学习时长
    today_study_bookings = Booking.objects.filter(
        user=request.user,
        booking_date=today,
        status__in='completed'
    )
    
    today_hours = sum(booking.duration_hours for booking in today_study_bookings)
    
    has_today_actions = today_bookings.filter(
        status__in=['reserved', 'in_use']
    ).exists()
    
    recent_bookings = Booking.objects.filter(user=request.user).order_by('-created_at')[:5]
    
    stats = {
        'total': total_bookings,
        'active': active_bookings,
        'upcoming': upcoming_bookings,
        'completed': completed_bookings,
        'today_hours': round(today_hours, 1),
    }

    # 本周学习时长与目标
    start_of_week = today - timedelta(days=today.weekday())
    week_bookings = Booking.objects.filter(
        user=request.user,
        booking_date__gte=start_of_week,
        status__in=['in_use', 'completed']
    )
    
    week_hours = sum(booking.duration_hours for booking in week_bookings)
    week_goal = 12
    week_progress = min(100, int((week_hours / week_goal) * 100)) if week_goal > 0 else 0

    # 举报统计
    user_reports = ViolationReport.objects.filter(reporter=request.user)
    successful_reports = user_reports.filter(status='verified').count()
    pending_count = user_reports.filter(status='pending').count()  
    recent_reports = user_reports.order_by('-created_at')[:3]
    
    # 志愿者/管理员特有数据
    pending_reports = None
    pending_reports_count = 0
    upcoming_shifts = None
    upcoming_shifts_count = 0
    reports_handled = 0
    responsible_rooms = []
    volunteer_hours = profile.volunteer_hours
    
    if user_role in ['admin', 'super_admin', 'volunteer']:
        if user_role in ['admin', 'super_admin']:
            pending_reports = ViolationReport.objects.filter(status='pending').order_by('-created_at')[:5]
            pending_reports_count = ViolationReport.objects.filter(status='pending').count()
        elif user_role == 'volunteer' and profile.volunteer_areas:
            room_ids = [int(id.strip()) for id in profile.volunteer_areas.split(',') if id.strip()]
            pending_reports = ViolationReport.objects.filter(
                status='pending',
                booking__study_room_id__in=room_ids
            ).order_by('-created_at')[:5]
            pending_reports_count = ViolationReport.objects.filter(
                status='pending',
                booking__study_room_id__in=room_ids
            ).count()

    # 志愿者特有的值班信息
    if user_role == 'volunteer':
        upcoming_shifts = VolunteerShift.objects.filter(
            volunteer=request.user,
            shift_date__gte=today,
            status__in=['scheduled', 'checked_in']
        ).order_by('shift_date', 'start_time')[:5]
        upcoming_shifts_count = VolunteerShift.objects.filter(
            volunteer=request.user,
            shift_date__gte=today,
            status__in=['scheduled', 'checked_in']
        ).count()
        reports_handled = ViolationReport.objects.filter(processed_by=request.user).count()
        
        if profile.volunteer_areas:
            room_ids = [int(id.strip()) for id in profile.volunteer_areas.split(',') if id.strip()]
            responsible_rooms = StudyRoom.objects.filter(id__in=room_ids)

        pending_checkout_shifts: QuerySet[VolunteerShift] = VolunteerShift.objects.filter(
            volunteer=request.user,
            status='checked_in',
            shift_date=today
        )
        
        for shift in pending_checkout_shifts:
            messages.warning(
                request, 
                f'⚠️ 您有值班未签退！值班时间：{shift.start_time}-{shift.end_time}，请及时签退。'
            )

    # 封禁状态检查
    is_banned = profile.is_banned()
    ban_message = profile.get_ban_message()

    
    
    return render(request, 'campus_studyroom/user/dashboard.html', {
        'profile': profile,
        'bookings': bookings,
        'today_bookings': today_bookings,
        'has_today_actions': has_today_actions,
        'recent_bookings': recent_bookings,
        'stats': stats,
        'today_hours': round(today_hours, 1),
        'week_hours': round(week_hours, 1),
        'week_goal': week_goal,
        'week_progress': week_progress,
        'user': request.user,
        'current_date': today.strftime("%Y-%m-%d"),
        'user_reports_count': user_reports.count(),
        'successful_reports': successful_reports,
        'pending_count': pending_count,
        'recent_reports': recent_reports,
        'user_role': user_role,
        'pending_reports': pending_reports,
        'pending_reports_count': pending_reports_count,
        'upcoming_shifts': upcoming_shifts,
        'upcoming_shifts_count': upcoming_shifts_count,
        'reports_handled': reports_handled,
        'responsible_rooms': responsible_rooms,
        'volunteer_hours': volunteer_hours,
        'is_banned': is_banned,
        'ban_message': ban_message,
    })

@login_required
@role_required(['volunteer'])
def volunteer_check_list(request):
    """志愿者待检查预约列表"""
    user_profile = request.user.userprofile
    today = timezone.now().date()
    now = timezone.now()

    # 获取志愿者负责的自习室
    if user_profile.volunteer_areas:
        room_ids = [int(id.strip()) for id in user_profile.volunteer_areas.split(',') if id.strip()]
        studyrooms = StudyRoom.objects.filter(id__in=room_ids)
    else:
        studyrooms = StudyRoom.objects.all()
        room_ids = studyrooms.values_list('id', flat=True)
    
    # 暂离超时预警
    temp_leave_warning = Booking.objects.filter(
        study_room_id__in=room_ids,
        status='temp_leave',
        temp_leave_time__isnull=False,
        temp_leave_time__gte=now - timedelta(minutes=30), 
        temp_leave_time__lte=now - timedelta(minutes=25) 
    ).select_related('user', 'seat', 'study_room')
    
    # 未签到预警
    no_show_warning = Booking.objects.filter(
        study_room_id__in=room_ids,
        booking_date=today,
        status='reserved',
        start_time__lte=now.time(),  
        check_in_time__isnull=True
    ).select_related('user', 'seat', 'study_room')
   
    # 被举报预警
    reported_warning = ViolationReport.objects.filter(
        booking__study_room_id__in=room_ids,
        status='pending'
    ).select_related('reporter', 'offender', 'booking', 'booking__study_room', 'booking__seat')
    
    check_bookings = []
    booking_ids = set()
    
    for booking in temp_leave_warning:
        if booking.id not in booking_ids:
            booking_ids.add(booking.id)
            check_bookings.append({
                'id': booking.id,
                'type': 'temp_leave',
                'type_display': '暂离超时预警',
                'booking': booking,
                'user': booking.user,
                'study_room': booking.study_room,
                'seat': booking.seat,
                'start_time': booking.start_time,
                'end_time': booking.end_time,
                'warning_time': booking.temp_leave_time,
                'status': booking.status,
                'description': f'用户已暂离 { (now - booking.temp_leave_time).seconds // 60 } 分钟，即将超时'
            })
    
    for booking in no_show_warning:
        if booking.id not in booking_ids:
            booking_ids.add(booking.id)
            check_bookings.append({
                'id': booking.id,
                'type': 'no_show',
                'type_display': '未签到',
                'booking': booking,
                'user': booking.user,
                'study_room': booking.study_room,
                'seat': booking.seat,
                'start_time': booking.start_time,
                'end_time': booking.end_time,
                'warning_time': None,
                'status': booking.status,
                'description': f'预约开始时间已过 { (datetime.combine(today, booking.start_time) - now).seconds // 60 } 分钟，尚未签到'
            })
    
    for report in reported_warning:
        booking = report.booking
        if booking.id not in booking_ids:
            booking_ids.add(booking.id)
            check_bookings.append({
                'id': booking.id,
                'type': 'reported',
                'type_display': '被举报',
                'booking': booking,
                'report': report,
                'user': booking.user,
                'study_room': booking.study_room,
                'seat': booking.seat,
                'start_time': booking.start_time,
                'end_time': booking.end_time,
                'warning_time': report.created_at,
                'status': booking.status,
                'description': f'被 {report.reporter.username} 举报: {report.get_violation_type_display()}'
            })
    
    check_bookings.sort(key=lambda x: (
        0 if x['type'] == 'temp_leave' else 1 if x['type'] == 'no_show' else 2,
        x['start_time'] if x['start_time'] else time(23, 59)
    ))
    
    stats = {
        'total': len(check_bookings),
        'temp_leave': len([b for b in check_bookings if b['type'] == 'temp_leave']),
        'no_show': len([b for b in check_bookings if b['type'] == 'no_show']),
        'reported': len([b for b in check_bookings if b['type'] == 'reported']),
    }
    
    check_type = request.GET.get('type', '')
    if check_type:
        check_bookings = [b for b in check_bookings if b['type'] == check_type]
    
    studyroom_id = request.GET.get('studyroom', '')
    if studyroom_id:
        check_bookings = [b for b in check_bookings if str(b['study_room'].id) == studyroom_id]
    
    # 分页
    paginator = Paginator(check_bookings, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    return render(request, 'campus_studyroom/volunteer/check_list.html', {
        'check_items': page_obj,
        'stats': stats,
        'studyrooms': studyrooms,
        'check_type': check_type,
        'selected_studyroom': studyroom_id,
    })


@login_required
def user_profile(request):
    """用户个人资料管理"""
    try:
        profile = UserProfile.objects.get(user=request.user)
    except UserProfile.DoesNotExist:
        profile = UserProfile.objects.create(user=request.user)
    
    if request.method == 'POST':
        form = UserProfileForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, '资料更新成功！')
            return redirect('user_dashboard')
        else:
            messages.error(request, '请修正以下错误')
    else:
        form = UserProfileForm(instance=profile)
    
    return render(request, 'campus_studyroom/user/profile_edit.html', {
        'form': form,
        'profile': profile
    })

@login_required
def profile_view(request):
    """查看个人资料"""
    profile = get_object_or_404(UserProfile, user=request.user)
    return render(request, 'campus_studyroom/user/profile_view.html', {
        'profile': profile
    })

@login_required
def report_center(request):
    """举报中心首页"""
    my_reports = ViolationReport.objects.filter(reporter=request.user)
    my_reports_count = my_reports.count()
    pending_count = my_reports.filter(status='pending').count()
    verified_count = my_reports.filter(status='verified').count()
    successful_reports = my_reports.filter(status='verified').count()
    recent_reports = my_reports.order_by('-created_at')[:5]
    pending_reports_count = ViolationReport.objects.filter(status='pending').count()
    
    user_role = request.user.userprofile.role
    show_pending_link = user_role in ['volunteer', 'admin', 'super_admin']
    
    return render(request, 'campus_studyroom/user/report_center.html', {
        'my_reports_count': my_reports_count,
        'pending_count': pending_count,
        'verified_count': verified_count,
        'successful_reports': successful_reports,
        'recent_reports': recent_reports,
        'pending_reports_count': pending_reports_count,
        'show_pending_link': show_pending_link,
        'user_role': user_role,
    })

@login_required
def submit_report_page(request):
    """提交举报页面"""
    studyrooms = StudyRoom.objects.filter(is_active=True)
    return render(request, 'campus_studyroom/user/submit_report.html', {
        'studyrooms': studyrooms
    })

@login_required
def my_reports(request):
    """我的举报记录"""
    my_reports_list = ViolationReport.objects.filter(reporter=request.user).order_by('-created_at')
    my_violations = ViolationReport.objects.filter(offender=request.user).order_by('-created_at')
    
    paginator = Paginator(my_reports_list, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    return render(request, 'campus_studyroom/user/my_reports.html', {
        'my_reports': page_obj,
        'my_violations': my_violations,
    })

@login_required
@role_required(['volunteer', 'admin', 'super_admin'])
def pending_reports(request):
    """待处理举报列表（志愿者/管理员共用）"""
    user_profile = request.user.userprofile
    user_role = user_profile.role
    
    # 根据角色筛选可见的举报
    if user_role in ['admin', 'super_admin']:
        reports = ViolationReport.objects.filter(status='pending').order_by('-created_at')
    elif user_role == 'volunteer':
        if user_profile.volunteer_areas:
            room_ids = [int(id.strip()) for id in user_profile.volunteer_areas.split(',') if id.strip()]
            reports = ViolationReport.objects.filter(
                status='pending',
                booking__study_room_id__in=room_ids
            ).order_by('-created_at')
        else:
            reports = ViolationReport.objects.none()
    else:
        reports = ViolationReport.objects.none()

    paginator = Paginator(reports, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    return render(request, 'campus_studyroom/volunteer/pending_reports.html', {
        'reports': page_obj,
        'user_role': user_role,
    })
@login_required
def submit_violation_report(request):
    """提交违规举报"""
    if request.method == 'POST':
        studyroom_id = request.POST.get('studyroom_id')
        seat_id = request.POST.get('seat_id')
        booking_date = request.POST.get('booking_date')
        violation_type = request.POST.get('violation_type')
        description = request.POST.get('description')
        custom_title = request.POST.get('custom_title', '')
        evidence = request.FILES.get('evidence')
        
        if not all([studyroom_id, seat_id, booking_date, violation_type, description]):
            messages.error(request, '请填写所有必填项')
            return redirect('submit_report_page')
        
        try:
            studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
            seat = get_object_or_404(Seat, id=seat_id, study_room=studyroom)
            
            # 查找对应的预约记录
            bookings = Booking.objects.filter(
                seat=seat,
                booking_date=booking_date
            ).order_by('-created_at')
            
            if not bookings.exists():
                messages.error(request, f'未找到座位 {seat.seat_number} 在 {booking_date} 的预约记录')
                return redirect('submit_report_page')
            
            booking = bookings.first()
            
            if booking.user == request.user:
                messages.error(request, '不能举报自己的预约')
                return redirect('submit_report_page')
            
            existing_report = ViolationReport.objects.filter(
                reporter=request.user,
                booking=booking
            ).exists()
            
            if existing_report:
                messages.error(request, '您已经举报过该预约，请等待处理')
                return redirect('submit_report_page')
            
            # 处理其他类型的自定义标题
            final_description = description
            if violation_type == 'other' and custom_title:
                final_description = f'【{custom_title}】{description}'
            
            report = ViolationReport.objects.create(
                reporter=request.user,
                offender=booking.user,
                booking=booking,
                violation_type=violation_type,
                description=final_description,
                custom_title=custom_title if violation_type == 'other' else '',
                evidence=evidence,
                status='pending'
            )
            
            messages.success(request, f'举报已提交，管理员将尽快处理')
            
        except StudyRoom.DoesNotExist:
            messages.error(request, '自习室不存在')
        except Seat.DoesNotExist:
            messages.error(request, '座位不存在')
        except Exception as e:
            messages.error(request, f'提交失败：{str(e)}')
            logger.error(f"举报提交错误: {str(e)}")
        
        return redirect('my_reports')
    
    return redirect('report_center')

@login_required
def studyroom_list(request):
    """自习室列表"""
    from django.db.models import Count, Q
    
    studyrooms = StudyRoom.objects.annotate(
        available_seats_count=Count('seats', filter=Q(seats__status='available')),
        occupied_seats_count=Count('seats', filter=Q(seats__status='occupied')),
        reserved_seats_count=Count('seats', filter=Q(seats__status='reserved')),
        maintenance_seats_count=Count('seats', filter=Q(seats__status='maintenance'))
    )
    
    return render(request, 'campus_studyroom/studyroom/list.html', {
        'studyrooms': studyrooms,
    })   

@login_required
def seat_availability(request, studyroom_id):
    """查看自习室座位可用性"""
    studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
    seats = Seat.objects.filter(study_room=studyroom)
    
    # 座位统计
    seats_available = seats.filter(status='available').count()
    seats_occupied = seats.filter(status='occupied').count()
    seats_reserved = seats.filter(status='reserved').count()
    seats_maintenance = seats.filter(status='maintenance').count()
    
    return render(request, 'campus_studyroom/studyroom/availability.html', {
        'studyroom': studyroom,
        'seats': seats,
        'seats_available': seats_available,
        'seats_occupied': seats_occupied,
        'seats_reserved': seats_reserved,
        'seats_maintenance': seats_maintenance
    })

@login_required
def select_seat(request, studyroom_id):
    """选择座位页面"""
    user_profile = request.user.userprofile

    # 检查用户是否可预约
    if not user_profile.can_book():
        messages.error(request, user_profile.get_ban_message())
        return redirect('student_dashboard')
    
    studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
    if not studyroom.is_active:
        messages.error(request, f'自习室「{studyroom.name}」当前已关闭，无法预约座位')
        return redirect('studyroom_list')
    
    seats = Seat.objects.filter(study_room=studyroom).order_by('row', 'column')
    
    user_profile = request.user.userprofile
    max_advance_days = user_profile.advance_booking_days

    # 获取用户选择的日期和时间
    date_str = request.GET.get('date')
    start_str = request.GET.get('start')
    end_str = request.GET.get('end')
    
    selected_date = None
    selected_start = None
    selected_end = None
    conflicting_seat_ids = []
    
    today = timezone.localtime(timezone.now()).date()
    max_allowed_date = today + timedelta(days=max_advance_days)
    
    now = timezone.localtime(timezone.now())
    current_time = now.time()
    current_time_str = current_time.strftime('%H:%M')
    
    if date_str and start_str and end_str:
        try:
            selected_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            
            if selected_date > max_allowed_date:
                messages.error(request, f'您最多只能预约未来 {max_advance_days} 天的座位')
                selected_date = today
                date_str = today.strftime('%Y-%m-%d')
            
            selected_start = datetime.strptime(start_str, '%H:%M').time()
            selected_end = datetime.strptime(end_str, '%H:%M').time()
            
            if selected_date == today and selected_start < current_time:
                messages.warning(request, f'今天不能选择已经过去的时间，已自动调整为 {current_time_str}')
                selected_start = current_time
                start_str = current_time_str
                end_datetime = datetime.combine(today, selected_start) + timedelta(hours=2)
                selected_end = end_datetime.time()
                end_str = selected_end.strftime('%H:%M')
            
            # 查找已冲突的座位
            conflicting_bookings = Booking.objects.filter(
                study_room=studyroom,
                booking_date=selected_date,
                status__in=['reserved', 'in_use', 'temp_leave'],
                start_time__lt=selected_end,
                end_time__gt=selected_start
            ).values_list('seat_id', flat=True)
            conflicting_seat_ids = list(conflicting_bookings)
        except ValueError:
            pass

    # 标记座位的可选状态
    for seat in seats:
        if seat.status == 'maintenance':
            seat.display_status = 'maintenance'
            seat.display_status_text = '维修中'
            seat.is_selectable = False
        elif seat.id in conflicting_seat_ids:
            seat.display_status = 'unavailable'
            seat.display_status_text = '已被预约'
            seat.is_selectable = False
        elif selected_date and selected_start and selected_end:
            user_conflict = Booking.objects.filter(
                user=request.user,
                booking_date=selected_date,
                status__in=['reserved', 'in_use'],
                start_time__lt=selected_end,
                end_time__gt=selected_start
            ).exists()
            if user_conflict:
                seat.display_status = 'unavailable'
                seat.display_status_text = '您已有冲突预约'
                seat.is_selectable = False
            else:
                seat.display_status = 'available'
                seat.display_status_text = '可预约'
                seat.is_selectable = True
        else:
            seat.display_status = 'available'
            seat.display_status_text = '请先选择时间'
            seat.is_selectable = False
    
    user_bookings_today = Booking.objects.filter(
        user=request.user,
        booking_date=today,
        status__in=['reserved', 'in_use']
    )
    
    open_time = studyroom.open_time if studyroom.open_time else time(8, 0)
    close_time = studyroom.close_time if studyroom.close_time else time(22, 0)
    hour_options = []
    current = datetime.combine(today, open_time)
    end_dt = datetime.combine(today, close_time)
    
    while current <= end_dt:
        time_str = current.strftime('%H:%M')
        hour_options.append(time_str)
        current += timedelta(minutes=30)
    if hour_options and hour_options[-1] != close_time.strftime('%H:%M'):
        hour_options.append(close_time.strftime('%H:%M'))
    
    durations = [1, 2, 3, 4]
    
    default_date = date_str if date_str else today.strftime('%Y-%m-%d')
    if default_date > max_allowed_date.strftime('%Y-%m-%d'):
        default_date = today.strftime('%Y-%m-%d')
    
    default_start = start_str if start_str else '09:00'
    default_end = end_str if end_str else '11:00'
    
    context = {
        'studyroom': studyroom,
        'seats': seats,
        'user_bookings_today': user_bookings_today,
        'today': today,
        'current_time': current_time_str,
        'max_booking_date': max_allowed_date,
        'open_time': open_time,
        'close_time': close_time,
        'hour_options': hour_options,
        'durations': durations,
        'selected_date': default_date,
        'selected_start': default_start,
        'selected_end': default_end,
        'user_role': user_profile.role,
        'max_advance_days': max_advance_days,
    }
    return render(request, 'campus_studyroom/booking/select_seat.html', context)
@login_required
def real_time_status(request, studyroom_id):
    """实时座位状态"""
    studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
    seats = Seat.objects.filter(study_room=studyroom).order_by('row', 'column')
    
    now = timezone.localtime(timezone.now())
    today = now.date()
    
    current_usage = Booking.objects.filter(
        study_room=studyroom,
        booking_date=today,
        status__in=['in_use', 'temp_leave']
    ).select_related('user', 'seat')
    
    occupied_seat_ids = []
    temp_leave_seat_ids = []
    
    for usage in current_usage:
        if usage.status == 'in_use':
            occupied_seat_ids.append(usage.seat.id)
        elif usage.status == 'temp_leave':
            temp_leave_seat_ids.append(usage.seat.id)
    
    maintenance_count = seats.filter(status='maintenance').count()
    available_count = 0
    occupied_count = len(occupied_seat_ids)
    temp_leave_count = len(temp_leave_seat_ids)

    # 标记每个座位的当前用户
    for seat in seats:
        seat.current_user = None
        seat.current_end_time = None
        
        if seat.id in occupied_seat_ids:
            for usage in current_usage:
                if usage.seat.id == seat.id and usage.status == 'in_use':
                    seat.current_user = usage.user.username
                    seat.current_end_time = usage.end_time.strftime('%H:%M')
                    break
            seat.status = 'occupied'
        elif seat.id in temp_leave_seat_ids:
            for usage in current_usage:
                if usage.seat.id == seat.id and usage.status == 'temp_leave':
                    seat.current_user = usage.user.username
                    seat.current_end_time = usage.end_time.strftime('%H:%M')
                    break
            seat.status = 'temp_leave'
        elif seat.status == 'maintenance':
            seat.status = 'maintenance'
        else:
            seat.status = 'available'
            available_count += 1
    
    response = render(request, 'campus_studyroom/studyroom/real_time_status.html', {
        'studyroom': studyroom,
        'seats': seats,
        'available_count': available_count,
        'occupied_count': occupied_count,
        'temp_leave_count': temp_leave_count,
        'maintenance_count': maintenance_count,
        'current_usage': current_usage,
        'now': now,
    })
    
    response['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response['Pragma'] = 'no-cache'
    response['Expires'] = '0'    
    return response
@login_required
def book_seat(request, seat_id):
    """预约座位"""
    user_profile = request.user.userprofile
    
    if not user_profile.can_book():
        messages.error(request, user_profile.get_ban_message())
        return redirect('student_dashboard')
    
    seat = get_object_or_404(Seat, id=seat_id)
    
    if not seat.study_room.is_active:
        messages.error(request, f'自习室「{seat.study_room.name}」当前已关闭，无法预约座位')
        return redirect('studyroom_list')
    
    initial_date = request.GET.get('date')
    initial_start = request.GET.get('start')
    initial_end = request.GET.get('end')
    
    
    if seat.status == 'maintenance':
        messages.error(request, '该座位正在维修中，暂时不可用')
        return redirect('select_seat', studyroom_id=seat.study_room.id)
    
    if request.method == 'POST':
        booking_date_str = request.POST.get('booking_date')
        start_time_str = request.POST.get('start_time')
        end_time_str = request.POST.get('end_time')
        notes = request.POST.get('notes', '')
        
        try:
            booking_date = datetime.strptime(booking_date_str, '%Y-%m-%d').date()
            start_time = datetime.strptime(start_time_str, '%H:%M').time()
            end_time = datetime.strptime(end_time_str, '%H:%M').time()
                        
            with transaction.atomic():
                seat_locked = Seat.objects.select_for_update().get(id=seat.id)
                
                if seat_locked.status == 'maintenance':
                    messages.error(request, '该座位正在维修中，暂时不可用')
                    return redirect('select_seat', studyroom_id=seat.study_room.id)

                today = timezone.now().date()
                max_allowed_date = today + timedelta(days=user_profile.advance_booking_days)
                
                if booking_date > max_allowed_date:
                    messages.error(
                        request, 
                        f'您最多只能预约未来 {user_profile.advance_booking_days} 天的座位。'
                        f'您当前选择的日期超出了允许范围。'
                    )
                    return redirect('select_seat', studyroom_id=seat.study_room.id)
                #双重冲突检测
                conflicting_user_bookings = Booking.objects.filter(
                    user=request.user,
                    booking_date=booking_date,
                    status__in=['reserved', 'in_use', 'temp_leave'],
                    start_time__lt=end_time,
                    end_time__gt=start_time
                )
                
                if conflicting_user_bookings.exists():
                    existing = conflicting_user_bookings.first()
                    
                    conflict_start = existing.start_time.strftime('%H:%M')
                    conflict_end = existing.end_time.strftime('%H:%M')
                    conflict_room = existing.study_room.name
                    conflict_seat = existing.seat.seat_number
                    
                    status_display = {
                        'reserved': '已预约',
                        'in_use': '正在使用',
                        'temp_leave': '暂离中'
                    }.get(existing.status, existing.status)
                    
                    messages.error(
                        request, 
                        f'您在该时间段已有{status_display}的预约：\n'
                        f'自习室：{conflict_room}，座位：{conflict_seat}\n'
                        f'时间：{conflict_start}-{conflict_end}\n'
                        f'请先处理现有预约或选择其他时间段。'
                    )
                    return redirect('select_seat', studyroom_id=seat.study_room.id)
                
                conflicting_bookings = Booking.objects.filter(
                    seat=seat_locked,
                    booking_date=booking_date,
                    status__in=['reserved', 'in_use', 'temp_leave'],
                    start_time__lt=end_time,
                    end_time__gt=start_time
                )
                
                if conflicting_bookings.exists():
                    messages.error(request, '该座位在该时间段已被他人预约')
                    return redirect('select_seat', studyroom_id=seat.study_room.id)
                
                if start_time < seat_locked.study_room.open_time or end_time > seat_locked.study_room.close_time:
                    messages.error(request, '预约时间必须在自习室开放时间内')
                    return redirect('select_seat', studyroom_id=seat.study_room.id)
                
                start_datetime = datetime.combine(booking_date, start_time)
                end_datetime = datetime.combine(booking_date, end_time)
                duration_hours = (end_datetime - start_datetime).total_seconds() / 3600
                
                if duration_hours < 1 or duration_hours > 4:
                    messages.error(request, '预约时长必须在1-4小时之间')
                    return redirect('select_seat', studyroom_id=seat.study_room.id)
                
                if booking_date == today:
                    now = timezone.now().time()
                    if start_time <= now:
                        messages.error(request, '今天预约不能选择已经过去的时间')
                        return redirect('select_seat', studyroom_id=seat.study_room.id)
                    
                # 创建预约
                booking = Booking.objects.create(
                    user=request.user,
                    seat=seat_locked,
                    study_room=seat_locked.study_room,
                    booking_date=booking_date,
                    start_time=start_time,
                    end_time=end_time,
                    status='reserved',
                    notes=notes
                )
                
                seat_locked.status = 'reserved'
                seat_locked.save()
                
                messages.success(request, f'成功预约座位 {seat.seat_number}')
                return redirect('student_dashboard')
            
        except ValueError as e:
            messages.error(request, '时间格式错误')
            return redirect('select_seat', studyroom_id=seat.study_room.id)
    
    now = timezone.localtime(timezone.now())  
    today = now.date()
    
    max_booking_date = today + timedelta(days=user_profile.advance_booking_days)

    # 生成日期按钮
    date_buttons = []
    days_range = (max_booking_date - today).days + 1
    for i in range(days_range):
        date = today + timedelta(days=i)
        if i == 0:
            label = "今天"
        elif i == 1:
            label = "明天"
        elif i == 2:
            label = "后天"
        else:
            weekday = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][date.weekday()]
            label = f"{date.month}月{date.day}日 {weekday}"
        date_buttons.append({'date': date, 'label': label})

    # 今天的最早可选开始时间
    min_start_time_for_today = None
    current_hour = now.hour
    current_minute = now.minute
    open_hour = seat.study_room.open_time.hour if seat.study_room.open_time else 8
    close_hour = seat.study_room.close_time.hour if seat.study_room.close_time else 22
    
    if current_hour >= open_hour:
        if current_minute < 30:
            min_hour = current_hour
            min_minute = 30
        else:
            min_hour = current_hour + 1
            min_minute = 0
        
        if min_hour < close_hour or (min_hour == close_hour and min_minute == 0):
            min_start_time_for_today = time(min_hour, min_minute)
    
    hour_options = list(range(open_hour, close_hour + 1))
    durations = [1, 2, 3, 4]
    open_time = seat.study_room.open_time if seat.study_room.open_time else time(8, 0)
    close_time = seat.study_room.close_time if seat.study_room.close_time else time(22, 0)

    # 计算初始时长
    initial_duration = 2  
    if initial_start and initial_end:
        try:
            start_parts = initial_start.split(':')
            end_parts = initial_end.split(':')
            start_hour = int(start_parts[0])
            end_hour = int(end_parts[0])
            start_minute = int(start_parts[1]) if len(start_parts) > 1 else 0
            end_minute = int(end_parts[1]) if len(end_parts) > 1 else 0
            
            total_minutes = (end_hour * 60 + end_minute) - (start_hour * 60 + start_minute)
            initial_duration = total_minutes / 60
            
            if initial_duration < 1 or initial_duration > 4 or initial_duration % 1 != 0:
                initial_duration = 2
            else:
                initial_duration = int(initial_duration)
        except (ValueError, IndexError):
            initial_duration = 2
    
    if not initial_date:
        initial_date = today.strftime('%Y-%m-%d')
    
    if not initial_start:
        initial_start = '09:00'
    
    if not initial_end:
        start_dt = datetime.combine(today, datetime.strptime(initial_start, '%H:%M').time())
        end_dt = start_dt + timedelta(hours=initial_duration)
        initial_end = end_dt.strftime('%H:%M')
    
    return render(request, 'campus_studyroom/booking/book_seat.html', {
        'seat': seat,
        'now': now,
        'today': today,
        'max_booking_date': max_booking_date,
        'date_buttons': date_buttons,
        'min_start_time': min_start_time_for_today,
        'hour_options': hour_options,
        'durations': durations,
        'open_time': open_time,
        'close_time': close_time,
        'initial_date': initial_date,
        'initial_start': initial_start,
        'initial_end': initial_end,
        'initial_duration': initial_duration,
    })

@login_required
def get_available_times(request, seat_id, date_str):
    """获取指定日期的可用时间"""
    seat = get_object_or_404(Seat, id=seat_id)
    
    try:
        selected_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        return JsonResponse({'error': '日期格式错误'}, status=400)
    
    open_time = seat.study_room.open_time if seat.study_room.open_time else time(8, 0)
    close_time = seat.study_room.close_time if seat.study_room.close_time else time(22, 0)
    
    booked_slots = Booking.objects.filter(
        seat=seat,
        booking_date=selected_date,
        status__in=['reserved', 'in_use']
    ).values_list('start_time', 'end_time')

    # 转换已预约时间为分钟数
    booked_minutes = []
    for start, end in booked_slots:
        start_minutes = start.hour * 60 + start.minute
        end_minutes = end.hour * 60 + end.minute
        booked_minutes.append((start_minutes, end_minutes))

    # 生成可用时间段
    available_times = []
    open_minutes = open_time.hour * 60 + open_time.minute
    close_minutes = close_time.hour * 60 + close_time.minute
    
    for minute in range(open_minutes, close_minutes, 30):
        is_available = True
        for booked_start, booked_end in booked_minutes:
            if minute >= booked_start and minute < booked_end:
                is_available = False
                break
        
        if is_available:
            hour = minute // 60
            min = minute % 60
            available_times.append(f"{hour:02d}:{min:02d}")

    # 今天不能显示已过时间
    today = timezone.now().date()
    if selected_date == today:
        now = timezone.now()
        current_minutes = now.hour * 60 + now.minute
        
        available_times = [
            t for t in available_times 
            if datetime.strptime(t, '%H:%M').time() > now.time()
        ]
    
    return JsonResponse({
        'available_times': available_times,
        'open_time': open_time.strftime('%H:%M'),
        'close_time': close_time.strftime('%H:%M')
    })

@login_required
def check_time_availability(request, seat_id):
    """检查时间段是否可用"""
    seat = get_object_or_404(Seat, id=seat_id)
    
    date_str = request.GET.get('date')
    start_time_str = request.GET.get('start_time')
    end_time_str = request.GET.get('end_time')
    
    if not all([date_str, start_time_str, end_time_str]):
        return JsonResponse({'error': '缺少参数'}, status=400)
    
    try:
        selected_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        start_time = datetime.strptime(start_time_str, '%H:%M').time()
        end_time = datetime.strptime(end_time_str, '%H:%M').time()
    except ValueError:
        return JsonResponse({'error': '时间格式错误'}, status=400)
    
    # 检查是否有冲突预约
    conflicting_bookings = Booking.objects.filter(
        seat=seat,
        booking_date=selected_date,
        status__in=['reserved', 'in_use'],
        start_time__lt=end_time,
        end_time__gt=start_time
    ).exists()
    
    open_time = seat.study_room.open_time if seat.study_room.open_time else time(8, 0)
    close_time = seat.study_room.close_time if seat.study_room.close_time else time(22, 0)   
    is_within_hours = start_time >= open_time and end_time <= close_time
    
    start_datetime = datetime.combine(selected_date, start_time)
    end_datetime = datetime.combine(selected_date, end_time)
    duration_hours = (end_datetime - start_datetime).total_seconds() / 3600
    
    valid_duration = 1 <= duration_hours <= 4
    
    today = timezone.now().date()
    if selected_date == today:
        now = timezone.now().time()
        is_today_valid = start_time > now
    else:
        is_today_valid = True
    
    return JsonResponse({
        'is_available': not conflicting_bookings and is_within_hours and valid_duration and is_today_valid,
        'conflicts': conflicting_bookings,
        'within_hours': is_within_hours,
        'valid_duration': valid_duration,
        'today_valid': is_today_valid
    })

@login_required
def booking_list(request):
    """显示用户的预约记录页面"""
    bookings = Booking.objects.filter(user=request.user)\
                              .select_related('study_room', 'seat')\
                              .order_by('-created_at')
    
    paginator = Paginator(bookings, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    return render(request, 'campus_studyroom/booking/booking_list.html', {
        'bookings': page_obj,
    })

@login_required
def cancel_booking(request, booking_id):
    """取消用户预约"""
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    
    if booking.status == 'reserved':
        now = timezone.now()
        booking_datetime = datetime.combine(booking.booking_date, booking.start_time)
        booking_datetime = timezone.make_aware(booking_datetime)
        
        time_diff = (booking_datetime - now).total_seconds() / 60
        
        if time_diff > 10:
            booking.status = 'cancelled'
            booking.save()
            booking.seat.status = 'available'
            booking.seat.save()
            messages.success(request, '预约已成功取消！')
        elif time_diff > 0:
            messages.error(request, f'预约开始前10分钟内不能取消，请在预约开始时间前10分钟以上取消')
        else:
            user_profile = request.user.userprofile
            user_profile.deduct_credit(10, f'预约未到 - {booking.booking_date} {booking.start_time}', booking)
            booking.status = 'no_show'
            booking.save()
            booking.seat.status = 'available'
            booking.seat.save()
            messages.error(request, f'预约已开始，无法取消！因未使用座位，扣除20信用分。当前信用分: {user_profile.credit_score}')
    else:
        messages.error(request, '该预约无法取消！')
   
    return redirect('booking_list')

@login_required
def check_in(request, booking_id):  
    """显示签到页面并处理签到请求"""
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    studyroom = booking.study_room
    now = timezone.localtime(timezone.now())

    today = now.date()
    current_time = now.time()

    # 检查座位是否被别人占用
    conflicting_usage = Booking.objects.filter(
        seat=booking.seat,
        booking_date=today,
        status__in=['in_use', 'temp_leave'],
        start_time__lte=current_time,
        end_time__gte=current_time
    ).exclude(user=request.user)
    
    if conflicting_usage.exists():
        conflict = conflicting_usage.first()
        messages.error(
            request, 
            f'签到失败！座位 {booking.seat.seat_number} 当前正在被用户 {conflict.user.username} 使用，'
            f'使用时间：{conflict.start_time}-{conflict.end_time}。请等待对方释放座位后再签到。'
        )
        return redirect('student_dashboard')
    
    # 签到时间窗口：
    booking_datetime = timezone.make_aware(
        datetime.combine(booking.booking_date, booking.start_time)
    )
    
    checkin_start = booking_datetime - timedelta(minutes=30)
    checkin_end = booking_datetime + timedelta(minutes=30)
    
    if request.method == 'POST':
        if now < checkin_start:
            messages.error(request, '签到时间未到，请在预约开始前30分钟内签到')
            return redirect('student_dashboard')
        
        if now > checkin_end:
            messages.error(request, '签到时间已过，无法签到')
            return redirect('student_dashboard')
        
        if booking.check_in_time:
            messages.warning(request, '您已经签到过了')
            return redirect('student_dashboard')
        
        checkin_type = request.POST.get('checkin_type', 'physical')
        
        try:
            user_lat = 0
            user_lng = 0
            virtual_strategy = ''
            virtual_notes = ''
            
            if checkin_type == 'physical':
                user_lat = float(request.POST.get('latitude', 0))
                user_lng = float(request.POST.get('longitude', 0))
                
                if user_lat == 0 or user_lng == 0:
                    messages.error(request, '无法获取有效的位置信息')
                    return render(request, 'campus_studyroom/booking/check_in.html', {
                        'booking': booking,
                        'studyroom': studyroom,
                        'checkin_start': checkin_start,
                        'checkin_end': checkin_end,
                        'can_check_in': checkin_start <= now <= checkin_end and not booking.check_in_time,
                        'now': now
                    })
                    
            elif checkin_type == 'virtual':
                if not studyroom.allow_virtual_checkin:
                    messages.error(request, '该自习室未启用虚拟签到功能')
                    return redirect('check_in', booking_id=booking_id)
                
                if not studyroom.latitude or not studyroom.longitude:
                    messages.error(request, '自习室未设置位置信息，无法进行虚拟签到')
                    return redirect('check_in', booking_id=booking_id)
                
                virtual_code = request.POST.get('virtual_code', '')
                if hasattr(studyroom, 'virtual_checkin_code') and studyroom.virtual_checkin_code:
                    if not virtual_code or virtual_code != studyroom.virtual_checkin_code:
                        messages.error(request, '虚拟签到码错误或缺失')
                        return redirect('check_in', booking_id=booking_id)
                
                frontend_lat = request.POST.get('latitude')
                frontend_lng = request.POST.get('longitude')
                
                if frontend_lat and frontend_lng:
                    user_lat = float(frontend_lat)
                    user_lng = float(frontend_lng)
                    virtual_strategy = request.POST.get('virtual_strategy', 'frontend_generated')
                else:
                    # 自动生成虚拟位置
                    try:
                        if hasattr(studyroom, 'generate_virtual_position') and callable(studyroom.generate_virtual_position):
                            virtual_position = studyroom.generate_virtual_position()
                            user_lat = float(virtual_position[0])
                            user_lng = float(virtual_position[1])
                        else:
                            import random
                            base_lat = float(studyroom.latitude)
                            base_lng = float(studyroom.longitude)
                            offset_range = 0.0009
                            user_lat = base_lat + random.uniform(-offset_range, offset_range)
                            user_lng = base_lng + random.uniform(-offset_range, offset_range)
                    except Exception as e:
                        messages.error(request, f'生成虚拟位置失败: {str(e)}')
                        return redirect('check_in', booking_id=booking_id)
                
                virtual_strategy = request.POST.get('virtual_strategy', 'default_random')
                virtual_notes = request.POST.get('virtual_notes', '虚拟签到')
                
            elif checkin_type == 'manual':
                user_lat = float(request.POST.get('manual_lat', 0))
                user_lng = float(request.POST.get('manual_lng', 0))
                
                if user_lat == 0 or user_lng == 0:
                    messages.error(request, '请输入有效的坐标')
                    return redirect('check_in', booking_id=booking_id)
                    
                virtual_notes = '手动输入位置签到'
                virtual_strategy = 'manual_input'
                
                if not studyroom.allow_virtual_checkin:
                    messages.error(request, '该自习室未启用手动位置签到功能')
                    return redirect('check_in', booking_id=booking_id)
            
            if user_lat == 0 or user_lng == 0:
                messages.error(request, '无法获取有效的位置信息')
                return render(request, 'campus_studyroom/booking/check_in.html', {
                    'booking': booking,
                    'studyroom': studyroom,
                    'checkin_start': checkin_start,
                    'checkin_end': checkin_end,
                    'can_check_in': checkin_start <= now <= checkin_end and not booking.check_in_time,
                    'now': now
                })
            
            # 计算距离并验证
            distance = None
            if studyroom.latitude and studyroom.longitude:
                distance = calculate_distance_meters(
                    user_lat, user_lng, 
                    studyroom.latitude, studyroom.longitude
                )
                
                if checkin_type == 'physical' and distance > studyroom.checkin_radius:
                    messages.error(request, 
                        f'距离自习室 {int(distance)} 米，超过允许范围 ({studyroom.checkin_radius} 米)'
                    )
                    return render(request, 'campus_studyroom/booking/check_in.html', {
                        'booking': booking,
                        'studyroom': studyroom,
                        'checkin_start': checkin_start,
                        'checkin_end': checkin_end,
                        'can_check_in': checkin_start <= now <= checkin_end and not booking.check_in_time,
                        'now': now
                    })
                
            # 创建签到记录
            checkin_record = CheckinRecord.objects.create(
                booking=booking,
                user=request.user,
                studyroom=studyroom,
                checkin_latitude=user_lat,
                checkin_longitude=user_lng,
                checkin_type=checkin_type,
                virtual_position_strategy=virtual_strategy,
                is_success=True,
                notes=virtual_notes
            )
            
            location_name = get_location_name(user_lat, user_lng)
            if not location_name and checkin_type == 'virtual':
                location_name = f"虚拟位置（{virtual_notes}）"
            elif not location_name:
                location_name = f"坐标: {user_lat:.6f}, {user_lng:.6f}"
            
            user_profile = request.user.userprofile
            
            late_minutes = (now - booking_datetime).total_seconds() / 60
            
            if late_minutes <= 0:
                user_profile.add_credit(5, f'成功签到 - {booking.start_time}', booking)
                messages.success(request, f'签到成功！获得5信用分。当前信用分: {user_profile.credit_score}')
            elif late_minutes <= 10:
                user_profile.deduct_credit(2, f'轻微迟到 - 迟到{int(late_minutes)}分钟', booking)
                messages.warning(request, f'您迟到了{int(late_minutes)}分钟，扣除2信用分。当前信用分: {user_profile.credit_score}')
            elif late_minutes <= 20:
                user_profile.deduct_credit(3, f'迟到 - 迟到{int(late_minutes)}分钟', booking)
                messages.warning(request, f'您迟到了{int(late_minutes)}分钟，扣除3信用分。当前信用分: {user_profile.credit_score}')
            elif late_minutes <= 30:
                user_profile.deduct_credit(5, f'严重迟到 - 迟到{int(late_minutes)}分钟', booking)
                messages.warning(request, f'您迟到了{int(late_minutes)}分钟，扣除5信用分。当前信用分: {user_profile.credit_score}')
            
            today = now.date()
            if user_profile.last_use_date:
                if user_profile.last_use_date == today - timedelta(days=1):
                    user_profile.consecutive_days += 1
                    user_profile.add_credit(
                        1, 
                        f'连续使用第{user_profile.consecutive_days}天', 
                        booking
                    )
                    messages.info(request, f'连续使用{user_profile.consecutive_days}天，获得1信用分！')
                elif user_profile.last_use_date != today:
                    user_profile.consecutive_days = 1
            else:
                user_profile.consecutive_days = 1
            
            user_profile.last_use_date = today
            user_profile.save()

            # 更新预约记录
            booking.check_in_time = now
            booking.check_in_latitude = user_lat
            booking.check_in_longitude = user_lng
            booking.check_in_location_name = location_name
            booking.actual_checkin_time = now
            booking.status = 'in_use'
            booking.save()
            
            seat = booking.seat
            seat.status = 'occupied'
            seat.is_occupied = True
            seat.save()
            
            if checkin_type == 'physical':
                if distance:
                    messages.success(request, f'签到成功！位置：{location_name}（距离自习室 {int(distance)} 米）')
                else:
                    messages.success(request, f'签到成功！位置：{location_name}')
            elif checkin_type == 'virtual':
                if distance:
                    messages.success(request, f'虚拟签到成功！模拟位置距离自习室 {int(distance)} 米')
                else:
                    messages.success(request, f'虚拟签到成功！')
            else:
                messages.success(request, f'手动位置签到成功！位置：{location_name}')
            
            return redirect('student_dashboard')
            
        except (ValueError, TypeError) as e:
            messages.error(request, f'位置信息错误：{str(e)}')
            return render(request, 'campus_studyroom/booking/check_in.html', {
                'booking': booking,
                'studyroom': studyroom,
                'checkin_start': checkin_start,
                'checkin_end': checkin_end,
                'can_check_in': checkin_start <= now <= checkin_end and not booking.check_in_time,
                'now': now
            })
    
    return render(request, 'campus_studyroom/booking/check_in.html', {
        'booking': booking,
        'studyroom': studyroom,
        'checkin_start': checkin_start,
        'checkin_end': checkin_end,
        'can_check_in': checkin_start <= now <= checkin_end and not booking.check_in_time,
        'now': now
    })

@login_required
def check_out(request, booking_id):
    """签退"""
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    
    if booking.status != 'in_use':
        messages.error(request, '当前状态无法签退')
        return redirect('student_dashboard')
    
    now = timezone.localtime(timezone.now())
    end_datetime = timezone.make_aware(
        datetime.combine(booking.booking_date, booking.end_time)
    )
    
    time_diff = (end_datetime - now).total_seconds() / 60
    
    if abs(time_diff) > 30:
        messages.error(request, f'签退时间超出范围！请在预约结束时间（{booking.end_time}）前后30分钟内签退。')
        return redirect('student_dashboard')
    
    user_profile = request.user.userprofile
    
    if time_diff > 0:
        if time_diff <= 10:
            user_profile.deduct_credit(2, f'轻微早退 - 早退{int(time_diff)}分钟', booking)
            messages.warning(request, f'您早退了{int(time_diff)}分钟，扣除2信用分。当前信用分: {user_profile.credit_score}')
            booking.completion_reason = 'early_checkout'
            booking.points_deducted = 2
        elif time_diff <= 20:
            user_profile.deduct_credit(3, f'早退 - 早退{int(time_diff)}分钟', booking)
            messages.warning(request, f'您早退了{int(time_diff)}分钟，扣除3信用分。当前信用分: {user_profile.credit_score}')
            booking.completion_reason = 'early_checkout'
            booking.points_deducted = 3
        elif time_diff <= 30:
            user_profile.deduct_credit(5, f'严重早退 - 早退{int(time_diff)}分钟', booking)
            messages.warning(request, f'您早退了{int(time_diff)}分钟，扣除5信用分。当前信用分: {user_profile.credit_score}')
            booking.completion_reason = 'early_checkout'
            booking.points_deducted = 5
        else:
            messages.error(request, f'请在预约结束时间前后30分钟内签退')
            return redirect('student_dashboard')
    else:
        user_profile.add_credit(3, f'成功签退 - {booking.end_time}', booking)
        messages.success(request, f'签退成功！获得3信用分。当前信用分: {user_profile.credit_score}')
        booking.completion_reason = 'normal'
        booking.points_deducted = 0
    
    booking.check_out_time = now
    booking.status = 'completed'
    booking.save()
    
    seat = booking.seat
    seat.status = 'available'
    seat.is_occupied = False
    seat.save()
    
    return redirect('student_dashboard')

@login_required
def checkin_history(request, booking_id):
    """查看签到历史记录"""
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    checkin_records = CheckinRecord.objects.filter(booking=booking).order_by('-checkin_time')
    
    return render(request, 'campus_studyroom/booking/checkin_history.html', {
        'booking': booking,
        'checkin_records': checkin_records,
    })

@login_required
def temp_leave(request, booking_id):
    """暂离功能"""
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    
    if booking.status != 'in_use':
        messages.error(request, '当前状态无法暂离')
        return redirect('student_dashboard')
    
    booking.status = 'temp_leave'
    booking.temp_leave_time = timezone.now()
    booking.temp_leave_count += 1
    booking.save()
    
    messages.success(request, '您已暂离，座位将保留30分钟。请及时返回签到。')
    return redirect('student_dashboard')

@login_required
def return_from_leave(request, booking_id):
    """暂离返回"""
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    
    if booking.status != 'temp_leave':
        messages.error(request, '当前状态无法返回')
        return redirect('student_dashboard')
    
    now = timezone.now()
    if booking.temp_leave_time and (now - booking.temp_leave_time).total_seconds() > 30 * 60:
        booking.status = 'completed'
        booking.seat.status = 'available'
        booking.seat.save()
        booking.save()
        messages.warning(request, '暂离超时，座位已释放')
    else:
        booking.status = 'in_use'
        booking.save()
        messages.success(request, '欢迎回来，继续使用座位')
    
    return redirect('student_dashboard')

@login_required
def apply_volunteer(request):
    """申请成为志愿者"""
    if request.user.userprofile.role == 'volunteer':
        messages.info(request, '您已经是志愿者了')
        return redirect('student_dashboard')
    
    existing_application = VolunteerApplication.objects.filter(
        user=request.user,
        status__in=['pending', 'primary_passed']
    ).exists()
    
    if existing_application:
        messages.warning(request, '您已经提交过志愿者申请，请等待审核')
        return redirect('student_dashboard')
    
    if request.method == 'POST':
        motivation = request.POST.get('motivation')
        experience = request.POST.get('experience', '')
        available_time = request.POST.get('available_time')
        
        VolunteerApplication.objects.create(
            user=request.user,
            real_name=request.user.userprofile.real_name,
            student_id=request.user.userprofile.student_id,
            department=request.user.userprofile.department,
            phone=request.user.userprofile.phone,
            motivation=motivation,
            experience=experience,
            available_time=available_time,
            status='pending'
        )
        
        messages.success(request, '志愿者申请已提交，请等待审核')
        return redirect('student_dashboard')
    
    return render(request, 'campus_studyroom/user/apply_volunteer.html')


@login_required
def my_applications(request):
    """我的申请中心"""
    try:
        application = VolunteerApplication.objects.filter(user=request.user).latest('created_at')
        has_application = True
    except VolunteerApplication.DoesNotExist:
        application = None
        has_application = False
    
    has_pending = VolunteerApplication.objects.filter(
        user=request.user,
        status='pending'
    ).exists()
    
    return render(request, 'campus_studyroom/user/my_applications.html', {
        'application': application,
        'has_application': has_application,
        'has_pending_application': has_pending,
    })

@login_required
def credit_logs(request):
    """信用分记录页面"""
    from .models import CreditLog
    credit_logs = CreditLog.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'campus_studyroom/user/credit_logs.html', {
        'credit_logs': credit_logs
    })


def can_user_book(user, booking_date):
    """检查用户是否可以预约"""
    try:
        profile = user.userprofile
        
        if profile.ban_until and profile.ban_until > booking_date:
            days_left = (profile.ban_until - booking_date).days
            return False, f'您因信用分过低被封禁，剩余 {days_left} 天解禁（{profile.ban_until}）'
        if profile.credit_score < 10:
            return False, f'您的信用分过低（{profile.credit_score}分），暂时无法预约座位。请按时签到签退积累信用分。'
        
        return True, '可以预约'
    except UserProfile.DoesNotExist:
        return True, '可以预约'
    
@login_required
@role_required(['volunteer'])
def volunteer_shifts(request):
    """志愿者值班列表"""
    shifts = VolunteerShift.objects.filter(
        volunteer=request.user,
        shift_date__gte=timezone.now().date()
    ).order_by('shift_date', 'start_time')
    
    return render(request, 'campus_studyroom/volunteer/shifts.html', {
        'shifts': shifts,
    })


@login_required
@role_required(['volunteer'])
def volunteer_shift_checkin(request, shift_id):
    """值班签到"""
    shift = get_object_or_404(VolunteerShift, id=shift_id, volunteer=request.user)
    
    if shift.status != 'scheduled':
        messages.error(request, '该值班已处理')
        return redirect('volunteer_shifts')
    
    now = timezone.localtime(timezone.now())
    shift_date = shift.shift_date
    start_datetime = datetime.combine(shift_date, shift.start_time)
    start_datetime = timezone.make_aware(start_datetime)
    
    time_diff = (now - start_datetime).total_seconds() / 60
    
    if now < start_datetime - timedelta(minutes=30):
        messages.error(request, f'签到时间未到，请在值班开始前30分钟内签到（开始时间：{shift.start_time}）')
    elif time_diff > 30:
        messages.error(request, f'签到时间已过，已超过30分钟，请联系管理员处理（开始时间：{shift.start_time}）')
    else:
        shift.check_in()
        if time_diff <= 0:
            messages.success(request, f'值班签到成功！准时签到，开始时间: {shift.start_time}')
        elif time_diff <= 10:
            messages.warning(request, f'值班签到成功！轻微迟到{int(time_diff)}分钟，开始时间: {shift.start_time}')
        elif time_diff <= 30:
            messages.warning(request, f'值班签到成功！迟到{int(time_diff)}分钟，开始时间: {shift.start_time}')
    
    return redirect('volunteer_shifts')


@login_required
@role_required(['volunteer'])
def volunteer_shift_checkout(request, shift_id):
    """值班签退"""
    shift = get_object_or_404(VolunteerShift, id=shift_id, volunteer=request.user)
    
    if shift.status != 'checked_in':
        messages.error(request, '请先签到')
        return redirect('volunteer_shifts')
    
    now = timezone.localtime(timezone.now())
    shift_date = shift.shift_date
    end_datetime = datetime.combine(shift_date, shift.end_time)
    end_datetime = timezone.make_aware(end_datetime)
    
    time_diff = (end_datetime - now).total_seconds() / 60
    
    if now < end_datetime - timedelta(minutes=30):
        messages.error(request, f'签退时间未到，请在值班结束前30分钟内签退（结束时间：{shift.end_time}）')
    elif time_diff < -30:
        messages.warning(request, f'签退时间已过，已超过30分钟，系统将自动记录（结束时间：{shift.end_time}）')
        shift.check_out()
        messages.success(request, f'值班签退成功！获得15信用分')
    else:
        shift.check_out()
        if time_diff >= 0:
            messages.success(request, f'值班签退成功！获得15信用分，结束时间: {shift.end_time}')
        else:
            early_minutes = int(abs(time_diff))
            messages.info(request, f'值班签退成功！提前{early_minutes}分钟签退，获得15信用分，结束时间: {shift.end_time}')
    
    return redirect('volunteer_shifts')


# ==================== 管理员视图函数 ====================

@login_required
@user_passes_test(lambda u: u.is_superuser)
def admin_dashboard_old(request):
    """超级用户管理面板（保留原有）"""
    admins = User.objects.filter(is_staff=True, is_superuser=False)
    students = UserProfile.objects.filter(role='student')
    studyrooms = StudyRoom.objects.all()
    
    pending_reports = ViolationReport.objects.filter(status='pending').count()
    
    return render(request, 'campus_studyroom/admin/dashboard_old.html', {
        'admins': admins,
        'students': students,
        'studyrooms': studyrooms,
        'pending_reports': pending_reports,
    })

@login_required
@role_required(['volunteer', 'admin', 'super_admin'])
def process_violation_report(request, report_id):
    """处理违规举报"""
    report = get_object_or_404(ViolationReport, id=report_id)
    user_profile = request.user.userprofile
    
    # 判断是处理模式还是查看模式
    is_processing = report.status == 'pending'

    # ========== 只有处理模式才拦截涉及自己的举报 ==========
    if is_processing:
        if request.user == report.reporter:
            messages.error(request, '您不能处理自己发起的举报')
            return redirect('pending_reports')
        
        if request.user == report.offender:
            messages.error(request, '您不能处理自己被举报的案件')
            return redirect('pending_reports')
    # ====================================================
    
    violation_points = {
        'no_show': 10,
        'late_checkin': 5,
        'early_checkout': 3,
        'temp_leave_timeout': 3,
        'checkout_timeout': 3,
        'damage': 20,
        'other': 5,
    }

    # ========== 只有处理模式才检查区域权限 ==========
    if is_processing:
        if user_profile.role == 'volunteer':
            if user_profile.volunteer_areas:
                room_ids = [int(id.strip()) for id in user_profile.volunteer_areas.split(',') if id.strip()]
                if report.booking.study_room.id not in room_ids:
                    messages.error(request, '您无权处理此区域的举报')
                    return redirect('pending_reports')
        elif user_profile.role not in ['admin', 'super_admin']:
            messages.error(request, '您没有权限处理举报')
            return redirect('user_dashboard')
    # ==================================================
    
    # 如果已经处理过，直接进入查看模式
    if report.status in ['verified', 'rejected']:
        return render(request, 'campus_studyroom/volunteer/view_report.html', {
            'report': report,
            'user_role': user_profile.role,
        })
    
    if request.method == 'POST':
        action = request.POST.get('action')
        admin_notes = request.POST.get('admin_notes', '')
        
        if action == 'verify':
            points_to_deduct = violation_points.get(report.violation_type, 5)
            #被举报人扣分
            offender_profile = report.offender.userprofile
            old_offender_score = offender_profile.credit_score
            offender_profile.credit_score = max(0, offender_profile.credit_score - points_to_deduct)
            offender_profile.total_violations += 1
            offender_profile.save()
            #日志记录
            CreditLog.objects.create(
                user=report.offender,
                points_change=-points_to_deduct,
                reason=f'违规举报核实 - {report.get_violation_type_display()} - 举报人:{report.reporter.username}',
                old_score=old_offender_score,
                new_score=offender_profile.credit_score,
                booking=report.booking
            )
            #举报人加分
            reporter_profile = report.reporter.userprofile
            old_reporter_score = reporter_profile.credit_score
            reporter_profile.credit_score += 5
            reporter_profile.successful_reports += 1
            reporter_profile.save()
            #日志记录
            CreditLog.objects.create(
                user=report.reporter,
                points_change=5,
                reason=f'成功举报 - 违规用户:{report.offender.username} - {report.get_violation_type_display()}',
                old_score=old_reporter_score,
                new_score=reporter_profile.credit_score,
                booking=report.booking
            )
            #释放座位
            booking = report.booking
            if booking.status in ['in_use', 'temp_leave', 'reserved']:
                if booking.status == 'reserved':
                    booking.status = 'cancelled'
                    booking.completion_reason = 'violation'
                else:
                    booking.status = 'completed'
                    booking.completion_reason = 'violation'
                    booking.check_out_time = timezone.now()
                
                booking.points_deducted = points_to_deduct
                booking.save()
                booking.seat.status = 'available'
                booking.seat.save()
                messages.info(request, f'已释放座位 {booking.seat.seat_number}')
            
            report.status = 'verified'
            report.points_deducted = points_to_deduct
            report.processed_by = request.user
            report.processed_at = timezone.now()
            report.admin_notes = admin_notes
            report.save()
            
            messages.success(request, f'已核实违规，扣除违规用户 {points_to_deduct} 分，奖励举报人 5 分')
            
        elif action == 'reject':
            report.status = 'rejected'
            report.processed_by = request.user
            report.processed_at = timezone.now()
            report.admin_notes = admin_notes
            report.save()
            messages.info(request, '已驳回举报')
        
        if user_profile.role == 'volunteer':
            return redirect('pending_reports')
        else:
            return redirect('pending_reports')
    
    return render(request, 'campus_studyroom/volunteer/process_report.html', {
        'report': report,
        'points': violation_points.get(report.violation_type, 5),
        'user_role': user_profile.role,
    })


@login_required
@role_required(['volunteer', 'admin', 'super_admin'])
def processed_reports(request):
    """已处理举报列表（志愿者/管理员共用）"""
    user_profile = request.user.userprofile
    user_role = user_profile.role
    
    if user_role in ['admin', 'super_admin']:
        reports = ViolationReport.objects.filter(status__in=['verified', 'rejected']).order_by('-processed_at')
    elif user_role == 'volunteer':
        if user_profile.volunteer_areas:
            room_ids = [int(id.strip()) for id in user_profile.volunteer_areas.split(',') if id.strip()]
            reports = ViolationReport.objects.filter(
                status__in=['verified', 'rejected'],
                booking__study_room_id__in=room_ids
            ).order_by('-processed_at')
        else:
            reports = ViolationReport.objects.none()
    else:
        reports = ViolationReport.objects.none()
    
    paginator = Paginator(reports, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    return render(request, 'campus_studyroom/volunteer/processed_reports.html', {
        'reports': page_obj,
        'user_role': user_role,
    })
@login_required
@user_passes_test(lambda u: u.is_superuser)
def approve_user(request, user_id):
    """管理员审批用户"""
    user_profile = get_object_or_404(UserProfile, id=user_id)
    if request.method == 'POST':
        user_profile.approved = True
        user_profile.save()
        messages.success(request, f'用户 {user_profile.user.username} 已激活')
        return redirect('admin_dashboard')
    return render(request, 'campus_studyroom/admin/approve.html', {'user_profile': user_profile})

@login_required
@role_required(['admin', 'super_admin'])
def admin_volunteer_applications(request):
    """管理员查看志愿者申请列表"""
    user_role = request.user.userprofile.role
    
    applications = VolunteerApplication.objects.filter(
        status__in=['pending', 'approved', 'rejected']
    ).order_by('-created_at')
    
    stats = {
        'total': applications.count(),
        'pending': applications.filter(status='pending').count(),
        'approved': applications.filter(status='approved').count(),
        'rejected': applications.filter(status='rejected').count(),
    }
    
    return render(request, 'campus_studyroom/admin/volunteer_applications.html', {
        'applications': applications,
        'stats': stats,
        'user_role': user_role,
    })

@login_required
@role_required(['admin', 'super_admin'])
def process_volunteer_application(request, app_id):
    """处理志愿者申请"""
    application = get_object_or_404(VolunteerApplication, id=app_id)
    user_role = request.user.userprofile.role

    if application.status != 'pending':
        messages.error(request, '该申请已处理过')
        return redirect('admin_volunteer_applications')
    
    if request.method == 'POST':
        action = request.POST.get('action')
        notes = request.POST.get('notes', '')
        
        if action == 'approve':
            application.status = 'approved'
            application.admin_notes = notes
            application.processed_by = request.user
            application.processed_at = timezone.now()
            application.save()
            
            profile = application.user.userprofile
            profile.role = 'volunteer'
            profile.advance_booking_days = 14  
            profile.save()
            
            messages.success(request, f'已批准 {application.user.username} 成为志愿者（可提前14天预约）')
            
        elif action == 'reject':
            application.status = 'rejected'
            application.admin_notes = notes
            application.processed_by = request.user
            application.processed_at = timezone.now()
            application.save()
            
            messages.info(request, f'已驳回 {application.user.username} 的志愿者申请')
        
        return redirect('admin_volunteer_applications')
    
    return render(request, 'campus_studyroom/admin/process_volunteer.html', {
        'application': application,
        'user_role': user_role,
    })

@login_required
@user_passes_test(lambda u: u.is_superuser)
def create_admin_user(request):
    """超级用户创建管理员"""
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            user.is_staff = True
            user.save()
            
            UserProfile.objects.create(
                user=user,
                role='admin',
                approved=True,
                email=form.cleaned_data['email'],
                real_name=user.username
            )
            messages.success(request, '管理员创建成功！')
            return redirect('admin_dashboard')
    else:
        form = UserRegistrationForm()
    return render(request, 'campus_studyroom/admin/create_user.html', {'form': form})

@login_required
@user_passes_test(lambda u: u.is_superuser)
def update_admin_user(request, admin_id):
    """更新管理员信息"""
    admin = get_object_or_404(User, id=admin_id, is_staff=True, is_superuser=False)
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST, instance=admin)
        if form.is_valid():
            admin = form.save()
            messages.success(request, '管理员信息更新成功！')
            return redirect('admin_dashboard')
    else:
        form = UserRegistrationForm(instance=admin)
    return render(request, 'campus_studyroom/admin/update_user.html', {'form': form, 'admin': admin})

@login_required
@user_passes_test(lambda u: u.is_superuser)
def delete_admin_user(request, admin_id):
    """删除管理员"""
    admin = get_object_or_404(User, id=admin_id, is_staff=True, is_superuser=False)
    if request.method == 'POST':
        admin.delete()
        messages.success(request, '管理员删除成功！')
        return redirect('admin_dashboard')
    return render(request, 'campus_studyroom/admin/delete_user.html', {'admin': admin})

@login_required
@user_passes_test(lambda u: u.is_superuser)
def create_studyroom(request):
    """创建自习室"""
    if request.method == 'POST':
        form = StudyRoomForm(request.POST)
        if form.is_valid():
            studyroom = form.save()
            messages.success(request, f'自习室 {studyroom.name} 创建成功！')
            return redirect('admin_dashboard')
    else:
        form = StudyRoomForm()
    return render(request, 'campus_studyroom/admin/create_studyroom.html', {'form': form})

@login_required
@user_passes_test(lambda u: u.is_superuser)
def update_studyroom(request, studyroom_id):
    """更新自习室信息"""
    studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
    if request.method == 'POST':
        form = StudyRoomForm(request.POST, instance=studyroom)
        if form.is_valid():
            form.save()
            messages.success(request, '自习室信息更新成功！')
            return redirect('admin_dashboard')
    else:
        form = StudyRoomForm(instance=studyroom)
    return render(request, 'campus_studyroom/admin/update_studyroom.html', {
        'form': form, 
        'studyroom': studyroom
    })

@login_required
@user_passes_test(lambda u: u.is_superuser)
def delete_studyroom(request, studyroom_id):
    """删除自习室"""
    studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
    if request.method == 'POST':
        studyroom.delete()
        messages.success(request, '自习室删除成功！')
        return redirect('admin_dashboard')
    return render(request, 'campus_studyroom/admin/delete_studyroom.html', {'studyroom': studyroom})

@login_required
@user_passes_test(lambda u: u.is_superuser)
def bulk_create_seats(request, studyroom_id):
    """批量创建座位（管理员专用）"""
    studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
    
    if request.method == 'POST':
        try:
            rows = int(request.POST.get('rows', 6))
            cols = int(request.POST.get('cols', 8))
            seat_status = request.POST.get('status', 'available')
            clear_existing = request.POST.get('clear_existing') == 'on'
            
            new_seats_count = rows * cols
            current_seats_count = Seat.objects.filter(study_room=studyroom).count()
            capacity = studyroom.capacity
            
            if capacity > 0:
                if clear_existing:
                    if new_seats_count > capacity:
                        messages.error(request, f'创建失败：自习室容量上限为 {capacity} 个座位，您尝试创建 {new_seats_count} 个座位，超出容量 {new_seats_count - capacity} 个。')
                        return redirect('bulk_create_seats', studyroom_id=studyroom.id)
                else:
                    total_after_create = current_seats_count + new_seats_count
                    if total_after_create > capacity:
                        messages.error(request, f'创建失败：当前已有 {current_seats_count} 个座位，容量上限为 {capacity} 个，再创建 {new_seats_count} 个座位后将超出容量 {total_after_create - capacity} 个。建议勾选「清空现有座位」后重试。')
                        return redirect('bulk_create_seats', studyroom_id=studyroom.id)
            
            if clear_existing:
                Seat.objects.filter(study_room=studyroom).delete()
                messages.info(request, f'已清空自习室 {studyroom.name} 的所有座位')
                current_seats_count = 0
            
            created_count = 0
            # 双重循环创建座位
            for row in range(1, rows + 1):
                for col in range(1, cols + 1):
                    seat_number = f"{row}{col}"
                    
                    if not Seat.objects.filter(
                        study_room=studyroom,
                        row=row,
                        column=col
                    ).exists():
                        Seat.objects.create(
                            study_room=studyroom,
                            seat_number=seat_number,
                            row=row,
                            column=col,
                            status=seat_status
                        )
                        created_count += 1
            
            final_count = Seat.objects.filter(study_room=studyroom).count()
            
            if capacity > 0 and final_count > capacity:
                messages.warning(request, f'⚠️ 警告：当前座位总数 {final_count} 已超过容量上限 {capacity} 个，建议立即处理。')
            else:
                messages.success(request, f'成功为自习室 {studyroom.name} 批量创建 {created_count} 个座位！布局：{rows}行 × {cols}列，当前座位总数：{final_count}/{capacity if capacity > 0 else "无限制"}')
            
            return redirect('studyroom_detail', studyroom_id=studyroom.id)
            
        except ValueError as e:
            messages.error(request, '请输入有效的数字！')
        except Exception as e:
            messages.error(request, f'创建座位时出错：{str(e)}')
    
    existing_seats = Seat.objects.filter(study_room=studyroom)
    current_count = existing_seats.count()
    capacity = studyroom.capacity
    is_full = capacity > 0 and current_count >= capacity
    remaining_capacity = (capacity - current_count) if capacity > 0 else '无限制'
    
    return render(request, 'campus_studyroom/admin/bulk_create_seats.html', {
        'studyroom': studyroom,
        'existing_seats_count': current_count,
        'capacity': capacity,
        'is_full': is_full,
        'remaining_capacity': remaining_capacity,
        'seat_status_choices': Seat.STATUS_CHOICES if hasattr(Seat, 'STATUS_CHOICES') 
                              else [('available', '可用'), ('occupied', '占用'), ('maintenance', '维修')]
    })
@login_required
def studyroom_detail(request, studyroom_id):
    if not (request.user.is_superuser or request.user.is_staff):
        messages.error(request, '您没有权限访问此页面')
        return redirect('studyroom_list')
    
    studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
    seats = Seat.objects.filter(study_room=studyroom).order_by('row', 'column')
    
    context = {
        'studyroom': studyroom,
        'seats': seats,
        'seats_status': {
            'available': seats.filter(status='available').count(),
            'occupied': seats.filter(status='occupied').count(),
            'maintenance': seats.filter(status='maintenance').count(),
            'total': seats.count(),
        }
    }
    return render(request, 'campus_studyroom/admin/studyroom_detail.html', context)

@login_required
def clear_seats(request, studyroom_id):
    studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
    
    if not (request.user.is_superuser or request.user.is_staff):
        messages.error(request, '您没有权限执行此操作')
        return redirect('/admin/campus_studyroom/studyroom/')
    
    seat_count = Seat.objects.filter(study_room=studyroom).count()
    
    if request.method == 'POST':
        confirm_name = request.POST.get('confirm_name')
        
        if confirm_name == studyroom.name:
            Seat.objects.filter(study_room=studyroom).delete()
            messages.success(request, f'✅ 已成功清空自习室「{studyroom.name}」的所有座位')
            return redirect('/admin/campus_studyroom/studyroom/')
        else:
            messages.error(request, '❌ 自习室名称输入错误，操作已取消')
            return redirect('/admin/campus_studyroom/studyroom/')
    
    return render(request, 'campus_studyroom/admin/clear_seats.html', {
        'studyroom': studyroom,
        'seat_count': seat_count,
    })
@login_required
@user_passes_test(lambda u: u.is_superuser)
def manage_locations(request):
    """管理所有自习室位置"""
    studyrooms = StudyRoom.objects.all()
    return render(request, 'campus_studyroom/admin/locations.html', {
        'studyrooms': studyrooms
    })

@login_required
@user_passes_test(lambda u: u.is_superuser)
def update_studyroom_location(request, studyroom_id):
    """更新自习室位置"""
    studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
    
    if request.method == 'POST':
        try:
            latitude = float(request.POST.get('latitude', 0))
            longitude = float(request.POST.get('longitude', 0))
            checkin_radius = float(request.POST.get('checkin_radius', 100))
            
            studyroom.latitude = latitude if latitude != 0 else None
            studyroom.longitude = longitude if longitude != 0 else None
            studyroom.checkin_radius = checkin_radius
            studyroom.save()
            
            messages.success(request, f'自习室 {studyroom.name} 位置已更新')
            return redirect('manage_locations')
        except ValueError:
            messages.error(request, '请输入有效的数字')
    
    return render(request, 'campus_studyroom/admin/update_location.html', {
        'studyroom': studyroom
    })

@user_passes_test(lambda u: u.is_staff)
def checkin_records(request):
    """管理员查看所有签到记录"""
    records = CheckinRecord.objects.all().order_by('-checkin_time')
    
    checkin_type = request.GET.get('type', '')
    if checkin_type:
        records = records.filter(checkin_type=checkin_type)
    
    studyroom_id = request.GET.get('studyroom', '')
    if studyroom_id:
        records = records.filter(studyroom_id=studyroom_id)
    
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    if date_from:
        records = records.filter(checkin_time__date__gte=date_from)
    if date_to:
        records = records.filter(checkin_time__date__lte=date_to)
    
    return render(request, 'campus_studyroom/admin/checkin_records.html', {
        'records': records,
        'studyrooms': StudyRoom.objects.all(),
    })

@user_passes_test(lambda u: u.is_staff)
def checkin_record_detail(request, record_id):
    """签到记录详情"""
    record = get_object_or_404(CheckinRecord, id=record_id)
    return render(request, 'campus_studyroom/admin/checkin_record_detail.html', {
        'record': record,
    })

# ==================== 超级管理员专用视图 ====================

@login_required
@user_passes_test(lambda u: u.is_superuser)
def manage_users(request):
    """用户管理（超级管理员专用）"""
    users = User.objects.all().select_related('userprofile').order_by('-date_joined')
    
    role_filter = request.GET.get('role', '')
    if role_filter:
        users = users.filter(userprofile__role=role_filter)
    
    search = request.GET.get('search', '')
    if search:
        users = users.filter(
            Q(username__icontains=search) | 
            Q(email__icontains=search) |
            Q(userprofile__real_name__icontains=search) |
            Q(userprofile__student_id__icontains=search)
        )
    
    paginator = Paginator(users, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    return render(request, 'campus_studyroom/super/manage_users.html', {
        'users': page_obj,
        'role_filter': role_filter,
        'search': search,
    })

@login_required
@user_passes_test(lambda u: u.is_superuser)
def update_user_role(request, user_id):
    """更新用户角色（超级管理员专用）"""
    user = get_object_or_404(User, id=user_id)
    profile = user.userprofile
    
    if request.method == 'POST':
        new_role = request.POST.get('role')
        volunteer_areas = request.POST.get('volunteer_areas', '')
        
        if new_role in ['student', 'volunteer', 'admin', 'super_admin']:
            profile.role = new_role
            profile.volunteer_areas = volunteer_areas
            
            if new_role == 'volunteer':
                profile.advance_booking_days = 14
            else:
                profile.advance_booking_days = 7
            
            profile.save()
            messages.success(request, f'用户 {user.username} 角色已更新为 {profile.get_role_display()}，可预约天数已更新')
        else:
            messages.error(request, '无效的角色')
        
        return redirect('manage_users')
    
    return render(request, 'campus_studyroom/super/update_role.html', {
        'target_user': user,
        'profile': profile,
    })
# ==================== API视图函数 ====================

def calculate_distance(user_location, studyroom_location):
    """计算两个地理位置之间的距离"""
    return geodesic(user_location, studyroom_location).km

def calculate_distance_meters(lat1, lon1, lat2, lon2):
    """计算两个坐标点之间的距离（米）- 精确版本"""
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    r = 6371 * 1000
    
    return c * r

def is_within_range(user_lat, user_lng, studyroom_lat, studyroom_lng, radius):
    """检查用户是否在指定范围内"""
    distance = calculate_distance_meters(user_lat, user_lng, studyroom_lat, studyroom_lng)
    return distance <= radius

def get_location_name(latitude, longitude):
    """根据坐标获取位置名称（简化版）"""
    if 30.10 < latitude < 30.20 and 114.50 < longitude < 114.60:
        return "黄冈师范学院附近"
    elif 30.12 < latitude < 30.13 and 114.56 < longitude < 114.57:
        return "黄冈师范学院图书馆"
    else:
        return f"坐标位置({latitude:.4f}, {longitude:.4f})"

class SignupAPI(CreateAPIView):
    """用户注册API"""
    serializer_class = UserSignupSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        role = request.data.get('role', 'student')
        user_profile = user.userprofile
        user_profile.role = role
        user_profile.save()

        messages.success(request, '用户注册成功')
        return Response({"message": "用户注册成功"}, status=status.HTTP_201_CREATED)

class LoginAPI(APIView):
    """用户登录API"""
    def post(self, request):
        username = request.data.get('username')
        password = request.data.get('password')

        user = authenticate(username=username, password=password)
        if user is None:
            return Response({"error": "用户名或密码错误"}, status=status.HTTP_401_UNAUTHORIZED)

        user_profile = user.userprofile

        if user_profile.role == 'student':
            return Response({
                "message": "学生登录成功",
                "profile": UserProfileSerializer(user_profile).data
            }, status=status.HTTP_200_OK)
        elif user_profile.role == 'volunteer':
            return Response({
                "message": "志愿者登录成功",
                "profile": UserProfileSerializer(user_profile).data
            }, status=status.HTTP_200_OK)
        elif user_profile.role == 'admin':
            return Response({
                "message": "管理员登录成功",
                "profile": UserProfileSerializer(user_profile).data
            }, status=status.HTTP_200_OK)
        elif user_profile.role == 'super_admin':
            return Response({
                "message": "超级管理员登录成功",
                "profile": UserProfileSerializer(user_profile).data
            }, status=status.HTTP_200_OK)

        return Response({"error": "无效的登录类型"}, status=status.HTTP_400_BAD_REQUEST)

class CreateStudyRoomAPI(APIView):
    """创建自习室API"""
    permission_classes = [IsAdminUser]

    def post(self, request):
        capacity = request.data.get('capacity', 10)
        image = request.data.get('image')

        request_data = request.data.copy()
        request_data['capacity'] = capacity

        serializer = StudyRoomSerializer(data=request_data)
        if serializer.is_valid():
            studyroom = serializer.save(owner=request.user)

            studyroom.latitude = request.data.get('latitude')
            studyroom.longitude = request.data.get('longitude')
            if image:
                studyroom.image = image
            studyroom.save()

            if capacity > 0:
                for seat_number in range(1, capacity + 1):
                    Seat.objects.create(
                        study_room=studyroom, 
                        seat_number=str(seat_number), 
                        status='available'
                    )

            return Response({
                'message': '自习室创建成功',
                'studyroom_id': studyroom.id,
                'capacity': capacity
            }, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class StudyRoomListAPI(APIView):
    """自习室列表API（带地理位置）"""
    def get(self, request):
        user_lat = request.query_params.get('lat')
        user_lng = request.query_params.get('lng')

        studyrooms = StudyRoom.objects.all()
        studyroom_data = []

        if user_lat and user_lng:
            user_location = (float(user_lat), float(user_lng))
            for studyroom in studyrooms:
                studyroom_location = (studyroom.latitude, studyroom.longitude)
                distance = calculate_distance(user_location, studyroom_location)
                
                available_seats = studyroom.seats.filter(status='available').count()
                
                studyroom_data.append({
                    "id": studyroom.id,
                    'name': studyroom.name,
                    'location': studyroom.location,
                    'distance': f"{distance:.2f} km",
                    'owner': studyroom.owner.username if studyroom.owner else "No Owner",
                    'capacity': studyroom.capacity,
                    'available_seats': available_seats,
                    'actual_seats': studyroom.seats.count(),
                    'is_full': (studyroom.capacity > 0) and (available_seats == 0),
                    'image': studyroom.image.url if studyroom.image else None,
                    'open_time': studyroom.open_time.strftime('%H:%M') if studyroom.open_time else None,
                    'close_time': studyroom.close_time.strftime('%H:%M') if studyroom.close_time else None,
                    'is_open_now': studyroom.is_open_now() if hasattr(studyroom, 'is_open_now') else True
                })
        else:
            for studyroom in studyrooms:
                available_seats = studyroom.seats.filter(status='available').count()
                
                studyroom_data.append({
                    'id': studyroom.id,
                    'name': studyroom.name,
                    'location': studyroom.location,
                    'owner': studyroom.owner.username if studyroom.owner else "No Owner",
                    'capacity': studyroom.capacity,
                    'available_seats': available_seats,
                    'actual_seats': studyroom.seats.count(),
                    'usage_rate': f"{(available_seats / studyroom.capacity * 100):.1f}%" if studyroom.capacity > 0 else "无限制",
                    'is_full': (studyroom.capacity > 0) and (available_seats == 0),
                    'image': studyroom.image.url if studyroom.image else None,
                    'open_time': studyroom.open_time.strftime('%H:%M') if studyroom.open_time else None,
                    'close_time': studyroom.close_time.strftime('%H:%M') if studyroom.close_time else None
                })

        if user_lat and user_lng:
            studyroom_data.sort(key=lambda x: float(x['distance'].split()[0]))
        
        return Response(studyroom_data)

class SeatAvailabilityAPI(APIView):
    """座位可用性API"""
    def get(self, request, studyroom_id):
        studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
        seats = studyroom.seats.all()
        serializer = SeatSerializer(seats, many=True)
        return Response({
            'studyroom_name': studyroom.name,
            'seats': serializer.data
        })

class UpdateStudyRoomAPI(APIView):
    """更新自习室API"""
    permission_classes = [IsAdminUser]

    def put(self, request, studyroom_id):
        studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
        
        new_capacity = request.data.get('capacity')
        if new_capacity is not None:
            new_capacity = int(new_capacity)
            current_seats_count = studyroom.seats.count()
            
            if new_capacity > 0 and new_capacity < current_seats_count:
                extra_seats = current_seats_count - new_capacity
                seats_to_delete = studyroom.seats.order_by('-id')[:extra_seats]
                seats_to_delete.delete()
                messages.info(request, f'已删除 {extra_seats} 个多余座位')
        
        serializer = StudyRoomSerializer(studyroom, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response({'message': '自习室更新成功'}, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
class UpdateStudentProfileAPI(APIView):
    """更新学生资料API"""
    def put(self, request, user_id):
        user_profile = get_object_or_404(UserProfile, user__id=user_id)
        serializer = UserProfileSerializer(user_profile, data=request.data, partial=True)

        if serializer.is_valid():
            serializer.save()
            return Response({'message': '资料更新成功'}, status=status.HTTP_200_OK)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class UserProfileAPI(APIView):
    """用户资料API"""
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        profiles = UserProfile.objects.all()
        serializer = UserProfileSerializer(profiles, many=True)
        return Response(serializer.data)

    def post(self, request, *args, **kwargs):
        serializer = UserProfileSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(user=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, *args, **kwargs):
        try:
            profile = UserProfile.objects.get(user=request.user)
        except UserProfile.DoesNotExist:
            return Response({"error": "用户资料不存在"}, status=status.HTTP_404_NOT_FOUND)

        serializer = UserProfileSerializer(profile, data=request.data, partial=False)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class ApproveUserAPI(APIView):
    """审批用户API"""
    permission_classes = [IsAuthenticated]

    def post(self, request, user_id, *args, **kwargs):
        if not (request.user.is_superuser or request.user.is_staff):
            return Response({'error': '无权审批用户'}, status=status.HTTP_403_FORBIDDEN)

        user_profile = get_object_or_404(UserProfile, id=user_id)
        user_profile.approved = True
        user_profile.save()
        return Response({'status': '用户已批准'}, status=status.HTTP_200_OK)

class RetrieveStudyRoomAPI(RetrieveAPIView):
    """获取自习室详情API"""
    permission_classes = [IsAuthenticated]
    queryset = StudyRoom.objects.all()
    serializer_class = StudyRoomSerializer

    def get(self, request, *args, **kwargs):
        studyroom = get_object_or_404(StudyRoom, id=kwargs.get('studyroom_id'))
        serializer = StudyRoomSerializer(studyroom)
        return Response(serializer.data, status=status.HTTP_200_OK)

class DeleteStudyRoomAPI(DestroyAPIView):
    """删除自习室API"""
    permission_classes = [IsAuthenticated]
    queryset = StudyRoom.objects.all()

    def delete(self, request, *args, **kwargs):
        studyroom = get_object_or_404(StudyRoom, id=kwargs.get('studyroom_id'))
        studyroom.delete()
        return Response({'status': '自习室已删除'}, status=status.HTTP_204_NO_CONTENT)

class BookSeatAPI(APIView):
    """预约座位API"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request, seat_id):
        seat = get_object_or_404(Seat, id=seat_id)
        
        if seat.status != 'available':
            return Response({'error': '该座位当前不可用'}, status=status.HTTP_400_BAD_REQUEST)
        
        data = request.data
        
        try:
            booking_date = datetime.strptime(data.get('booking_date'), '%Y-%m-%d').date()
            start_time = datetime.strptime(data.get('start_time'), '%H:%M').time()
            end_time = datetime.strptime(data.get('end_time'), '%H:%M').time()
            
            conflicting_bookings = Booking.objects.filter(
                seat=seat,
                booking_date=booking_date,
                status__in=['reserved', 'in_use'],
                start_time__lt=end_time,
                end_time__gt=start_time
            )
            
            if conflicting_bookings.exists():
                return Response({'error': '该时间段已被预约'}, status=status.HTTP_400_BAD_REQUEST)
            
            booking = Booking.objects.create(
                user=request.user,
                seat=seat,
                study_room=seat.study_room,
                booking_date=booking_date,
                start_time=start_time,
                end_time=end_time,
                status='reserved',
                notes=data.get('notes', '')
            )
            
            seat.status = 'reserved'
            seat.save()
            
            return Response({
                'message': '预约成功',
                'booking_id': booking.id,
                'seat_number': seat.seat_number,
                'studyroom': seat.study_room.name
            }, status=status.HTTP_201_CREATED)
            
        except ValueError as e:
            return Response({'error': '时间格式错误'}, status=status.HTTP_400_BAD_REQUEST)

class UserBookingsAPI(APIView):
    """用户预约记录API"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        status_filter = request.query_params.get('status', 'all')
        date_filter = request.query_params.get('date', 'all')
        
        bookings = Booking.objects.filter(user=request.user)
        
        if status_filter != 'all':
            bookings = bookings.filter(status=status_filter)
        
        if date_filter == 'today':
            today = timezone.now().date()
            bookings = bookings.filter(booking_date=today)
        elif date_filter == 'upcoming':
            today = timezone.now().date()
            bookings = bookings.filter(booking_date__gte=today, status__in=['reserved', 'in_use'])
        elif date_filter == 'past':
            today = timezone.now().date()
            bookings = bookings.filter(booking_date__lt=today)
        
        serializer = BookingSerializer(bookings.order_by('-booking_date', '-start_time'), many=True)
        return Response(serializer.data)
    

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def api_booking_checkin(request, booking_id):
    """API 签到接口"""
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    
    return JsonResponse({
        'success': True,
        'message': '签到成功',
        'booking_id': booking.id,
    })

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_user_checkin_records(request):
    """API 获取签到记录"""
    if request.user.is_staff:
        records = CheckinRecord.objects.all()
    else:
        records = CheckinRecord.objects.filter(user=request.user)
    
    records = records.order_by('-checkin_time')
    
    data = []
    for record in records:
        data.append({
            'id': record.id,
            'booking_id': record.booking_id,
            'studyroom_name': record.studyroom.name,
            'checkin_time': record.checkin_time,
            'checkin_type': record.checkin_type,
            'is_success': record.is_success,
            'distance': record.calculate_distance() if hasattr(record, 'calculate_distance') else None,
        })
    
    return JsonResponse({'records': data})

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def api_submit_violation_report(request):
    """API 提交违规举报"""
    booking_id = request.data.get('booking_id')
    violation_type = request.data.get('violation_type')
    description = request.data.get('description')
    
    booking = get_object_or_404(Booking, id=booking_id)
    
    if booking.user == request.user:
        return Response({'error': '不能举报自己的预约'}, status=status.HTTP_400_BAD_REQUEST)
    
    existing_report = ViolationReport.objects.filter(
        reporter=request.user,
        booking=booking,
        status='pending'
    ).exists()
    
    if existing_report:
        return Response({'error': '您已经举报过该预约'}, status=status.HTTP_400_BAD_REQUEST)
    
    report = ViolationReport.objects.create(
        reporter=request.user,
        offender=booking.user,
        booking=booking,
        violation_type=violation_type,
        description=description,
        status='pending'
    )
    
    return Response({
        'message': '举报已提交',
        'report_id': report.id
    }, status=status.HTTP_201_CREATED)

@login_required
@require_http_methods(["GET"])
def get_studyroom_seats(request, studyroom_id):
    """获取自习室的座位列表（用于举报功能）"""
    try:
        studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
        seats = Seat.objects.filter(study_room=studyroom)
        
        seat_list = []
        for seat in seats:
            seat_list.append({
                'id': seat.id,
                'seat_number': seat.seat_number,
                'status': seat.status,
                'is_available': seat.status == 'available'
            })
        
        return JsonResponse({
            'success': True,
            'seats': seat_list
        })
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=400)

@login_required
def get_seats_ajax(request, studyroom_id):
    """AJAX 获取座位图（用于动态刷新）"""
    studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
    seats = Seat.objects.filter(study_room=studyroom).order_by('row', 'column')
    
    date_str = request.GET.get('date')
    start_str = request.GET.get('start')
    end_str = request.GET.get('end')
    
    selected_date = None
    selected_start = None
    selected_end = None
    conflicting_seat_ids = []
    
    if date_str and start_str and end_str:
        try:
            selected_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            selected_start = datetime.strptime(start_str, '%H:%M').time()
            selected_end = datetime.strptime(end_str, '%H:%M').time()
            
            conflicting_bookings = Booking.objects.filter(
                study_room=studyroom,
                booking_date=selected_date,
                status__in=['reserved', 'in_use', 'temp_leave'],
                start_time__lt=selected_end,
                end_time__gt=selected_start
            ).values_list('seat_id', flat=True)
            conflicting_seat_ids = list(conflicting_bookings)
        except ValueError:
            pass
    
    for seat in seats:
        seat.available_in_selected_time = seat.id not in conflicting_seat_ids
    
    html = render_to_string('campus_studyroom/booking/seat_map.html', {
        'seats': seats,
        'selected_date': date_str,
        'selected_start': start_str,
        'selected_end': end_str,
    })
    
    return JsonResponse({
        'success': True,
        'seats_html': html
    })