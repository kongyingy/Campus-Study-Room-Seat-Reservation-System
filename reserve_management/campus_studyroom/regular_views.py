from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.contrib import messages
from django.contrib.auth import login, authenticate
from .models import StudyRoom, Seat, UserProfile
from .forms import UserRegistrationForm, UserProfileForm, StudyRoomForm


# ==================== 公共页面视图 ====================

def home(request):
    """首页视图"""
    return render(request, 'campus_studyroom/home.html')


def user_login(request):
    """用户登录视图 """
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, '登录成功！')
            return redirect('home')
        else:
            messages.error(request, '用户名或密码错误')
    return render(request, 'campus_studyroom/auth/login.html')


def user_logout(request):
    """用户退出登录视图"""
    from django.contrib.auth import logout
    logout(request)
    messages.success(request, '已成功退出')
    return redirect('home')


def user_register(request):
    """用户注册视图 """
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            
            # 自动创建用户资料，设置默认值
            profile = UserProfile.objects.create(
                user=user,
                role='student',
                approved=True,
                email=form.cleaned_data['email'],
                real_name=user.username,
                phone='',
                student_id='',
                department='',
                school='',
                admission_year=2022  # 默认入学年份
            )
            
            messages.success(request, '注册成功！请完善个人资料。')
            login(request, user)
            return redirect('user_profile') 
    else:
        form = UserRegistrationForm()
    return render(request, 'campus_studyroom/auth/register.html', {'form': form})




@login_required
def user_profile(request):
    """用户个人资料视图"""
    profile = UserProfile.objects.get(user=request.user)
    if request.method == 'POST':
        form = UserProfileForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, '资料更新成功！')
            return redirect('studyroom_list')
    else:
        form = UserProfileForm(instance=profile)
    return render(request, 'campus_studyroom/user/profile.html', {'form': form})


@login_required
def user_dashboard(request):
    """用户个人仪表板"""
    profile = UserProfile.objects.get(user=request.user)
    return render(request, 'campus_studyroom/user/dashboard.html', {
        'profile': profile,
    })


@login_required
def studyroom_list(request):
    """自习室列表视图"""
    studyrooms = StudyRoom.objects.all()
    return render(request, 'campus_studyroom/studyroom/list.html', {'studyrooms': studyrooms})


@login_required
def seat_availability(request, studyroom_id):
    """座位可用性视图"""
    studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
    seats = Seat.objects.filter(study_room=studyroom)
    return render(request, 'campus_studyroom/studyroom/availability.html', {
        'studyroom': studyroom, 
        'seats': seats
    })



@login_required
@user_passes_test(lambda u: u.userprofile.role == 'admin' or u.is_superuser)
def approve_user(request, user_id):
    """管理员审批用户视图"""
    user_profile = get_object_or_404(UserProfile, id=user_id)
    if request.method == 'POST':
        user_profile.approved = True
        user_profile.save()
        messages.success(request, f'用户 {user_profile.user.username} 已批准')
        return redirect('admin_dashboard')
    return render(request, 'campus_studyroom/admin/approve.html', {'user_profile': user_profile})


@login_required
@user_passes_test(lambda u: u.is_superuser)
def admin_dashboard(request):
    """超级管理员管理面板"""
    admins = User.objects.filter(is_staff=True, is_superuser=False)
    students = UserProfile.objects.filter(role='student')
    studyrooms = StudyRoom.objects.all()
    return render(request, 'campus_studyroom/admin/dashboard.html', {
        'admins': admins,
        'students': students,
        'studyrooms': studyrooms
    })


@login_required
@user_passes_test(lambda u: u.is_superuser)
def create_admin_user(request):
    """创建管理员用户"""
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.set_password(form.cleaned_data['password'])
            user.is_staff = True  
            user.save()
            UserProfile.objects.create(user=user, role='admin', approved=True)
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
            admin = form.save(commit=False)
            if form.cleaned_data.get('password'):
                admin.set_password(form.cleaned_data['password'])
            admin.save()
            messages.success(request, '管理员信息更新成功！')
            return redirect('admin_dashboard')
    else:
        form = UserRegistrationForm(instance=admin)
    return render(request, 'campus_studyroom/admin/update_user.html', {'form': form, 'admin': admin})


@login_required
@user_passes_test(lambda u: u.is_superuser)
def delete_admin_user(request, admin_id):
    """删除管理员用户"""
    admin = get_object_or_404(User, id=admin_id, is_staff=True, is_superuser=False)
    if request.method == 'POST':
        admin.delete()
        messages.success(request, '管理员删除成功！')
        return redirect('admin_dashboard')
    return render(request, 'campus_studyroom/admin/delete_user.html', {'admin': admin})


@login_required
@user_passes_test(lambda u: u.is_superuser)
def create_studyroom(request):
    """创建自习室 """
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
    """更新自习室信息 """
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