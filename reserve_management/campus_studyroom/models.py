# 基于 MIT 协议开源项目二次开发，本人独立完成信用分、封禁、志愿者等模型字段
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver
from datetime import date, datetime, time, timedelta
import random
import math


class StudyRoom(models.Model):
    """自习室模型"""
    name = models.CharField(max_length=100, verbose_name='自习室名称')
    location = models.CharField(max_length=200, verbose_name='位置描述')
    description = models.TextField(verbose_name='描述', blank=True)
    
    capacity = models.IntegerField(
        verbose_name='座位容量',
        default=0,
        help_text='0表示不限制'
    )
    
    open_time = models.TimeField(verbose_name='开放时间', default=time(8, 0))
    close_time = models.TimeField(verbose_name='关闭时间', default=time(22, 0))
    is_active = models.BooleanField(verbose_name='是否启用', default=True)
    
    # 实际位置坐标
    latitude = models.FloatField(
        null=True, 
        blank=True, 
        verbose_name='纬度',
        help_text='自习室的实际纬度坐标'
    )
    longitude = models.FloatField(
        null=True, 
        blank=True, 
        verbose_name='经度',
        help_text='自习室的实际经度坐标'
    )
    checkin_radius = models.FloatField(
        default=100, 
        verbose_name='签到半径(米)', 
        help_text='允许签到的最大距离（实际使用时）'
    )
    
    # 虚拟签到设置
    allow_virtual_checkin = models.BooleanField(
        verbose_name='允许虚拟签到',
        default=True,
        help_text='开启后，系统会模拟一个在有效范围内的虚拟位置进行签到'
    )

    VIRTUAL_POSITION_CHOICES = [
        ('random_in_radius', '在签到半径内随机位置'),
        ('fixed_nearby', '固定偏移位置（推荐）'),
        ('exact_location', '精确位置（用于测试边界）'),
    ]
    virtual_position_strategy = models.CharField(
        max_length=20,
        verbose_name='虚拟位置策略',
        choices=VIRTUAL_POSITION_CHOICES,
        default='fixed_nearby',
        help_text='虚拟签到时的位置模拟策略'
    )
    
    class Meta:
        verbose_name = '自习室'
        verbose_name_plural = '自习室'
        ordering = ['name']
        default_permissions = ()
        permissions = [
            ('add_studyroom', '可以添加自习室'),
            ('change_studyroom', '可以修改自习室'),
            ('delete_studyroom', '可以删除自习室'),
            ('view_studyroom', '可以查看自习室'),
        ]
    
    def __str__(self):
        return f"{self.name} ({self.location})"
    
    def actual_seats_count(self):
        """实际座位数"""
        return self.seats.count()
    
    def remaining_capacity(self):
        """剩余可添加座位数"""
        if self.capacity == 0:
            return None
        return max(0, self.capacity - self.actual_seats_count())
    
    def has_coordinates(self):
        """检查是否已设置坐标"""
        return self.latitude is not None and self.longitude is not None
    
    def generate_virtual_position(self):
        """生成虚拟签到位置 - 根据策略返回模拟坐标"""
        if not self.has_coordinates():
            return None
        
        EARTH_RADIUS = 6371000  # 地球半径（米）
        
        if self.virtual_position_strategy == 'random_in_radius':
            # 在半径内随机生成位置
            angle = random.uniform(0, 2 * math.pi)
            distance = random.uniform(1, self.checkin_radius * 0.8)
            
            lat_offset = (distance / EARTH_RADIUS) * (180 / math.pi)
            lng_offset = (distance / EARTH_RADIUS) * (180 / math.pi) / math.cos(self.latitude * math.pi / 180)
            
            virtual_lat = self.latitude + lat_offset * math.sin(angle)
            virtual_lng = self.longitude + lng_offset * math.cos(angle)
            
            return virtual_lat, virtual_lng, distance
            
        elif self.virtual_position_strategy == 'fixed_nearby':
            # 固定偏移30米
            offset_meters = 30
            lat_offset = (offset_meters / EARTH_RADIUS) * (180 / math.pi)
            lng_offset = (offset_meters / EARTH_RADIUS) * (180 / math.pi) / math.cos(self.latitude * math.pi / 180)
            
            virtual_lat = self.latitude + lat_offset
            virtual_lng = self.longitude + lng_offset
            
            return virtual_lat, virtual_lng, offset_meters
            
        elif self.virtual_position_strategy == 'exact_location':
            # 精确位置
            return self.latitude, self.longitude, 0.0
            
        return None
    
    def is_open_now(self):
        """判断自习室当前是否开放"""
        if not self.is_active:
            return False
        now = timezone.localtime(timezone.now()).time()
        return self.open_time <= now <= self.close_time


class CheckinRecord(models.Model):
    """签到记录 """
    booking = models.ForeignKey(
        'Booking',
        on_delete=models.CASCADE,
        verbose_name='预约记录',
        related_name='checkins'
    )
    user = models.ForeignKey(
        'auth.User',
        on_delete=models.CASCADE,
        verbose_name='用户'
    )
    studyroom = models.ForeignKey(
        StudyRoom,
        on_delete=models.CASCADE,
        verbose_name='自习室'
    )
    
    # 签到位置坐标
    checkin_latitude = models.FloatField(
        null=True,
        blank=True,
        verbose_name='签到纬度'
    )
    checkin_longitude = models.FloatField(
        null=True,
        blank=True,
        verbose_name='签到经度'
    )
    
    checkin_time = models.DateTimeField(
        verbose_name='签到时间',
        default=timezone.now
    )
    checkin_type = models.CharField(
        max_length=20,
        verbose_name='签到类型',
        choices=[
            ('physical', '实际位置签到'),
            ('virtual', '虚拟位置签到'),
            ('admin', '管理员协助签到')
        ]
    )
    is_success = models.BooleanField(
        verbose_name='是否成功',
        default=True
    )
    virtual_position_strategy = models.CharField(
        max_length=50,
        verbose_name='虚拟位置策略',
        blank=True,
        help_text='虚拟签到时使用的位置生成策略'
    )
    notes = models.TextField(
        verbose_name='备注',
        blank=True,
        help_text='签到备注信息'
    )
    
    class Meta:
        verbose_name = '签到记录'
        verbose_name_plural = '签到记录'
        ordering = ['-checkin_time']
        default_permissions = ()
        permissions = [
            ('add_checkinrecord', '可以添加签到记录'),
            ('change_checkinrecord', '可以修改签到记录'),
            ('delete_checkinrecord', '可以删除签到记录'),
            ('view_checkinrecord', '可以查看签到记录'),
        ]
    
    def __str__(self):
        return f"{self.user.username} - {self.studyroom.name} - {self.checkin_time}"
    
    def calculate_distance(self):
        """使用Haversine公式计算签到位置与自习室的距离（米）"""
        if not all([self.checkin_latitude, self.checkin_longitude, 
                   self.studyroom.latitude, self.studyroom.longitude]):
            return None
        
        from math import radians, cos, sin, sqrt, atan2
        
        lat1 = radians(self.studyroom.latitude)
        lon1 = radians(self.studyroom.longitude)
        lat2 = radians(self.checkin_latitude)
        lon2 = radians(self.checkin_longitude)
        
        dlon = lon2 - lon1
        dlat = lat2 - lat1
        a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
        c = 2 * atan2(sqrt(a), sqrt(1-a))
        radius = 6371000  # 地球半径（米）
        
        return c * radius
    
    def was_virtual(self):
        """是否是虚拟签到"""
        return self.checkin_type == 'virtual'
    
    def get_position_description(self):
        """获取位置描述文本"""
        if self.checkin_type == 'virtual':
            strategy_display = self.virtual_position_strategy
            if self.virtual_position_strategy == 'fixed_nearby':
                strategy_display = '固定附近'
            elif self.virtual_position_strategy == 'random_campus':
                strategy_display = '随机校园'
            elif self.virtual_position_strategy == 'out_of_range':
                strategy_display = '超出范围'
            return f"虚拟位置（策略：{strategy_display}）"
        
        elif self.checkin_type == 'physical':
            if self.calculate_distance():
                return f"实际位置（距离：{self.calculate_distance():.1f}米）"
            else:
                return "实际位置"
        
        elif self.checkin_type == 'manual':
            return "手动输入位置"
        
        return "未知位置类型"
    
    @property
    def get_virtual_strategy_display(self):
        """获取虚拟策略显示名称"""
        strategies = dict(StudyRoom.VIRTUAL_POSITION_CHOICES)
        return strategies.get(self.virtual_position_strategy, self.virtual_position_strategy)

class Seat(models.Model):
    """座位模型 """
    STATUS_CHOICES = [
        ('available', '可用'),
        ('occupied', '已占用'),
        ('reserved', '已预约'),
        ('maintenance', '维护中'),
    ]
    
    study_room = models.ForeignKey(
        'StudyRoom', 
        on_delete=models.CASCADE, 
        related_name='seats',
        verbose_name='所属自习室'
    )
    seat_number = models.CharField(max_length=10, verbose_name='座位编号')
    status = models.CharField(
        max_length=20, 
        choices=STATUS_CHOICES, 
        default='available',
        verbose_name='状态'
    )
    row = models.PositiveIntegerField(default=1, verbose_name='行')
    column = models.PositiveIntegerField(default=1, verbose_name='列')
    
    class Meta:
        verbose_name = '座位'
        verbose_name_plural = '座位管理'
        ordering = ['study_room', 'row', 'column']
        unique_together = ['study_room', 'seat_number']
        default_permissions = ()
        permissions = [
            ('add_seat', '可以添加座位'),
            ('change_seat', '可以修改座位'),
            ('delete_seat', '可以删除座位'),
            ('view_seat', '可以查看座位'),
        ]
    
    def __str__(self):
        return f"{self.study_room.name} - 座位{self.seat_number}"


class UserProfile(models.Model):
    """用户资料模型"""
    GENDER_CHOICES = [
        ('male', '男'),
        ('female', '女'),
    ]
    
    ROLE_CHOICES = [
        ('student', '普通学生'),
        ('volunteer', '志愿者'),
        ('admin', '普通管理员'),
        ('super_admin', '超级管理员'),
    ]
    
    SCHOOL_CHOICES = [
        ('黄冈师范学院', '黄冈师范学院'),
        ('其他学校', '其他学校'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, verbose_name='用户账户')
   
    # 基本信息
    real_name = models.CharField(max_length=50, verbose_name='真实姓名', blank=True, default='')
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, default='male', verbose_name='性别')
    birth_date = models.DateField(null=True, blank=True, verbose_name='出生日期')
    
    @property
    def age(self):
        """计算年龄"""
        if self.birth_date:
            today = date.today()
            return today.year - self.birth_date.year - (
                (today.month, today.day) < (self.birth_date.month, self.birth_date.day)
            )
        return None
    
    # 教育信息
    school = models.CharField(max_length=100, choices=SCHOOL_CHOICES, default='黄冈师范学院', verbose_name='学校')
    student_id = models.CharField(max_length=20, unique=True, verbose_name='学号', blank=True, null=True)
    department = models.CharField(max_length=100, verbose_name='院系', blank=True, default='')
    major = models.CharField(max_length=100, blank=True, verbose_name='专业')
    class_name = models.CharField(max_length=50, blank=True, verbose_name='班级')
    admission_year = models.IntegerField(verbose_name='入学年份', blank=True, null=True)
    phone = models.CharField(max_length=15, verbose_name='手机号码', blank=True, default='')
    email = models.EmailField(blank=True, verbose_name='电子邮箱')
    
    # 角色与权限
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='student', verbose_name='用户角色')
    approved = models.BooleanField(default=True, verbose_name='已激活')
    credit_score = models.IntegerField(default=100, verbose_name='信用分')
    total_violations = models.IntegerField(default=0, verbose_name='违规次数')
    successful_reports = models.IntegerField(default=0, verbose_name='成功举报次数')
    
    # 志愿者相关
    volunteer_hours = models.IntegerField(default=0, verbose_name='志愿服务时长')
    volunteer_areas = models.CharField(max_length=200, blank=True, verbose_name='负责区域', 
                                       help_text='可管理的自习室ID，多个用逗号分隔')
    
    # 预约权限
    advance_booking_days = models.IntegerField(
        default=7, 
        verbose_name='可提前预约天数',
        help_text='普通用户7天，志愿者可设为14天'
    )
    
    # 封禁信息
    ban_until = models.DateField(null=True, blank=True, verbose_name='禁止预约截止日期')
    ban_reason = models.CharField(max_length=200, blank=True, default='', verbose_name='封禁原因')
    ban_count = models.IntegerField(default=0, verbose_name='累计封禁次数')
    permanent_ban = models.BooleanField(default=False, verbose_name='是否永久封禁')
    
    # 连续使用统计
    consecutive_days = models.IntegerField(default=0, verbose_name='连续使用天数')
    last_use_date = models.DateField(null=True, blank=True, verbose_name='最后使用日期')
    
    # 登录统计
    last_login_date = models.DateField(null=True, blank=True, verbose_name='最后登录日期')
    consecutive_login_days = models.IntegerField(default=0, verbose_name='连续登录天数')
    
    # 根据角色自动分配
    can_manage_studyrooms = models.BooleanField(default=False, verbose_name='可管理自习室')
    can_manage_users = models.BooleanField(default=False, verbose_name='可管理用户')
    can_manage_reports = models.BooleanField(default=False, verbose_name='可处理举报')
    can_view_statistics = models.BooleanField(default=False, verbose_name='可查看统计')
    can_manage_volunteers = models.BooleanField(default=False, verbose_name='可管理志愿者')
    
    # 时间戳
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')
    
    class Meta:
        verbose_name = '用户资料'
        verbose_name_plural = '用户资料管理'
        default_permissions = ()
        permissions = [
            ('add_userprofile', '可以添加用户资料'),
            ('change_userprofile', '可以修改用户资料'),
            ('delete_userprofile', '可以删除用户资料'),
            ('view_userprofile', '可以查看用户资料'),
        ]
    
    def __str__(self):
        role_display = dict(self.ROLE_CHOICES).get(self.role, self.role)
        return f"{self.real_name} ({self.student_id}) - {role_display}"
    
    def is_banned(self):
        """检查用户是否被封禁"""
        if self.ban_until and self.ban_until > timezone.now().date():
            return True
        return False
    
    def can_book(self):
        """检查是否可预约"""
        if self.ban_until and self.ban_until > timezone.now().date():
            return False
        return self.credit_score >= 10
    
    def get_ban_message(self):
        """获取封禁提示信息"""
        if self.ban_until and self.ban_until > timezone.now().date():
            days_left = (self.ban_until - timezone.now().date()).days
            return f'您的信用分({self.credit_score})过低，已被禁止预约至 {self.ban_until}（剩余{days_left}天）。累计封禁次数：{self.ban_count}次。请按时签到签退积累信用分。'
        elif self.credit_score < 10:
            return f'您的信用分({self.credit_score})低于10分，暂时无法预约座位。请按时签到签退积累信用分。'
        return None
    
    def add_credit(self, points, reason, booking=None):
        """增加信用分，并自动解除封禁"""
        old_score = self.credit_score
        self.credit_score += points
        self.save()
        
        # 信用分恢复到10分以上时自动解除封禁
        if self.credit_score >= 10 and self.ban_until and self.ban_until > timezone.now().date():
            self.ban_until = None
            self.ban_reason = ''
            self.save()
        
        CreditLog.objects.create(
            user=self.user,
            points_change=points,
            reason=reason,
            old_score=old_score,
            new_score=self.credit_score,
            booking=booking
        )
    
    def deduct_credit(self, points, reason, booking=None):
        """扣除信用分，并自动触发封禁"""
        old_score = self.credit_score
        self.credit_score = max(0, self.credit_score - points)
        self.save()
        
        CreditLog.objects.create(
            user=self.user,
            points_change=-points,
            reason=reason,
            old_score=old_score,
            new_score=self.credit_score,
            booking=booking
        )
        
        self.total_violations += 1
        self.save()
        
        from django.utils import timezone
        from datetime import timedelta
        
        # 信用分低于10分时自动封禁
        if not self.ban_until and self.credit_score < 10:
            self.ban_count += 1
            self.save()
            
            # 第3次封禁起封禁30天，否则封禁7天
            if self.ban_count >= 3:
                self.ban_until = timezone.now().date() + timedelta(days=30)
                self.ban_reason = f'第{self.ban_count}次封禁，信用分低于10分（{self.credit_score}分），封禁30天'
                self.save()
                
                CreditLog.objects.create(
                    user=self.user,
                    points_change=0,
                    reason=f'【系统】封禁30天 - 第{self.ban_count}次封禁',
                    old_score=old_score,
                    new_score=self.credit_score,
                    booking=booking
                )
            else:
                self.ban_until = timezone.now().date() + timedelta(days=7)
                self.ban_reason = f'第{self.ban_count}次封禁，信用分低于10分（{self.credit_score}分），封禁7天'
                self.save()
                
                CreditLog.objects.create(
                    user=self.user,
                    points_change=0,
                    reason=f'【系统】封禁7天 - 第{self.ban_count}次封禁',
                    old_score=old_score,
                    new_score=self.credit_score,
                    booking=booking
                )
    
    def save(self, *args, **kwargs):
        """保存时根据角色自动设置权限"""
        if self.role == 'volunteer' and not self.pk:
            self.advance_booking_days = 14
        
        # 超级管理员：全部权限
        if self.role == 'super_admin':
            self.can_manage_studyrooms = True
            self.can_manage_users = True
            self.can_manage_reports = True
            self.can_view_statistics = True
            self.can_manage_volunteers = True
            
        # 普通管理员：自习室管理、举报处理、查看统计
        elif self.role == 'admin':
            self.can_manage_studyrooms = True
            self.can_manage_users = False
            self.can_manage_reports = True
            self.can_view_statistics = True
            self.can_manage_volunteers = False
            
        # 志愿者：举报处理权限
        elif self.role == 'volunteer':
            self.can_manage_studyrooms = False
            self.can_manage_users = False
            self.can_manage_reports = True
            self.can_view_statistics = False
            self.can_manage_volunteers = False
            
        # 普通学生：无任何管理权限
        else: 
            self.can_manage_studyrooms = False
            self.can_manage_users = False
            self.can_manage_reports = False
            self.can_view_statistics = False
            self.can_manage_volunteers = False
            
        super().save(*args, **kwargs)
        

class CreditLog(models.Model):
    """信用分变动日志"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='用户')
    points_change = models.IntegerField(verbose_name='变动积分', help_text='正数为加分，负数为扣分')
    reason = models.CharField(max_length=200, verbose_name='变动原因')
    old_score = models.IntegerField(verbose_name='变动前积分')
    new_score = models.IntegerField(verbose_name='变动后积分')
    booking = models.ForeignKey('Booking', on_delete=models.SET_NULL, null=True, blank=True, verbose_name='关联预约')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    
    class Meta:
        verbose_name = '信用分变动日志'
        verbose_name_plural = '信用分变动日志管理'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.user.username} - {self.points_change}分 - {self.reason[:20]}"


class Booking(models.Model):
    """预约记录模型 - 管理用户的座位预约"""
    STATUS_CHOICES = [
        ('reserved', '已预约'),
        ('in_use', '使用中'),
        ('temp_leave', '暂离中'),
        ('completed', '已完成'),
        ('cancelled', '已取消'),
        ('no_show', '未签到'),
    ]
    
    COMPLETION_REASON_CHOICES = [
        ('normal', '正常完成'),
        ('no_show', '预约未到'),
        ('temp_leave_timeout', '暂离超时'),
        ('checkout_timeout', '超时未签退'),
        ('early_checkout', '早退'),
        ('violation', '违规强制结束'), 
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='用户')
    seat = models.ForeignKey(Seat, on_delete=models.CASCADE, verbose_name='座位')
    study_room = models.ForeignKey(StudyRoom, on_delete=models.CASCADE, verbose_name='自习室')
    
    # 签到位置信息
    check_in_latitude = models.FloatField(null=True, blank=True, verbose_name='签到纬度')
    check_in_longitude = models.FloatField(null=True, blank=True, verbose_name='签到经度')
    check_in_location_name = models.CharField(
        max_length=200, 
        blank=True, 
        verbose_name='签到地点名称'
    )

    booking_date = models.DateField(verbose_name='预约日期')
    start_time = models.TimeField(verbose_name='开始时间')
    end_time = models.TimeField(verbose_name='结束时间')
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='reserved', verbose_name='状态')
    check_in_time = models.DateTimeField(null=True, blank=True, verbose_name='签到时间')
    check_out_time = models.DateTimeField(null=True, blank=True, verbose_name='签退时间')
    actual_checkin_time = models.DateTimeField(null=True, blank=True, verbose_name='实际签到时间')
    
    notes = models.TextField(blank=True, verbose_name='备注')
    
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    temp_leave_time = models.DateTimeField(null=True, blank=True, verbose_name='暂离开始时间')
    temp_leave_count = models.IntegerField(default=0, verbose_name='暂离次数')
    

    completion_reason = models.CharField(
        max_length=50, 
        choices=COMPLETION_REASON_CHOICES, 
        blank=True, 
        null=True,
        verbose_name='完成原因'
    )
    points_deducted = models.IntegerField(default=0, verbose_name='扣除积分')
    
    class Meta:
        verbose_name = '预约记录'
        verbose_name_plural = '预约记录管理'
        ordering = ['-booking_date', '-start_time']
        default_permissions = ()
        permissions = [
            ('add_booking', '可以添加预约记录'),
            ('change_booking', '可以修改预约记录'),
            ('delete_booking', '可以删除预约记录'),
            ('view_booking', '可以查看预约记录'),
        ]
    
    @property
    def duration_hours(self):
        """计算预约持续时间（小时）"""
        start_datetime = datetime.combine(self.booking_date, self.start_time)
        end_datetime = datetime.combine(self.booking_date, self.end_time)
        
        if self.end_time < self.start_time:
            end_datetime += timedelta(days=1)
        
        duration = end_datetime - start_datetime
        return round(duration.total_seconds() / 3600, 1)
    
    def __str__(self):
        return f"{self.user.username} - {self.seat.seat_number} - {self.booking_date}"


class ViolationReport(models.Model):
    """违规举报模型 """
    VIOLATION_TYPES = [
        ('no_show', '预约未到'),
        ('late_checkin', '迟到'),
        ('early_checkout', '早退'),
        ('damage', '损坏公物'),
        ('other', '其他'),
    ]
    
    STATUS_CHOICES = [
        ('pending', '待处理'),
        ('verified', '已核实'),
        ('rejected', '已驳回'),
    ]
    
    reporter = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='reported_violations',
        verbose_name='举报人'
    )
    offender = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='violations',
        verbose_name='违规人'
    )
    booking = models.ForeignKey(
        Booking, 
        on_delete=models.CASCADE,
        verbose_name='关联预约'
    )
    violation_type = models.CharField(
        max_length=20, 
        choices=VIOLATION_TYPES,
        verbose_name='违规类型'
    )
    description = models.TextField(verbose_name='举报描述')
    evidence = models.ImageField(
        upload_to='violation_evidence/', 
        blank=True, 
        null=True,
        verbose_name='证据图片'
    )
    status = models.CharField(
        max_length=20, 
        choices=STATUS_CHOICES, 
        default='pending',
        verbose_name='处理状态'
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='举报时间')
    processed_at = models.DateTimeField(null=True, blank=True, verbose_name='处理时间')
    processed_by = models.ForeignKey(
        User, 
        on_delete=models.SET_NULL, 
        null=True, 
        related_name='processed_reports',
        verbose_name='处理人'
    )
    points_deducted = models.IntegerField(default=0, verbose_name='扣除信用分')
    admin_notes = models.TextField(blank=True, verbose_name='处理备注')
    
    custom_title = models.CharField(max_length=100, blank=True, verbose_name='违规具体标题')
    
    class Meta:
        verbose_name = '违规举报'
        verbose_name_plural = '违规举报管理'
        ordering = ['-created_at']
        default_permissions = ()
        permissions = [
            ('add_violationreport', '可以添加违规举报'),
            ('change_violationreport', '可以修改违规举报'),
            ('delete_violationreport', '可以删除违规举报'),
            ('view_violationreport', '可以查看违规举报'),
        ]
    
    def __str__(self):
        if self.violation_type == 'other' and self.custom_title:
            return f"{self.reporter.username} 举报 {self.offender.username} - 其他违规（{self.custom_title}）"
        return f"{self.reporter.username} 举报 {self.offender.username} - {self.get_violation_type_display()}"

CREDIT_RULES = {
    'no_show': -20,           # 预约未到
    'late_checkin': -10,      # 迟到
    'early_checkout': -5,     # 早退
    'damage': -50,            # 损坏公物
    'other': -5,              # 其他违规
    'successful_report': 5,   # 成功举报
    'continuous_use': 1,      # 连续使用奖励
    'checkin_success': 5,     # 成功签到奖励
    'checkout_success': 3,    # 成功签退奖励
    'volunteer_service': 15,  # 志愿服务奖励
}

@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    """用户创建时自动创建对应的UserProfile"""
    if created:
        UserProfile.objects.create(user=instance)


@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    """用户保存时同步保存UserProfile"""
    try:
        instance.userprofile.save()
    except UserProfile.DoesNotExist:
        UserProfile.objects.create(user=instance)


@receiver(post_save, sender=Booking)
def update_seat_status_on_booking_change(sender, instance, **kwargs):
    """预约状态变更时自动更新座位状态"""
    seat = instance.seat
    
    if instance.status == 'cancelled':
        seat.status = 'available'
        seat.save()
    elif instance.status == 'reserved':
        seat.status = 'reserved'
        seat.save()
    elif instance.status == 'in_use':
        seat.status = 'occupied'
        seat.save()
    elif instance.status == 'completed':
        seat.status = 'available'
        seat.save()


@receiver(post_save, sender=Booking)
def check_booking_violation(sender, instance, **kwargs):
    """自动检测预约违规（预约完成但无签到记录）"""
    if instance.status == 'completed' and not instance.actual_checkin_time:
        from django.contrib.auth.models import User
        system_user, _ = User.objects.get_or_create(
            username='system',
            defaults={'email': 'system@campus.com'}
        )
        
        if not ViolationReport.objects.filter(
            booking=instance,
            violation_type='no_show',
            reporter__isnull=False
        ).exists():
            ViolationReport.objects.create(
                reporter=system_user, 
                offender=instance.user,
                booking=instance,
                violation_type='no_show',
                description='系统自动检测：预约未到（已完成但无签到记录）',
                status='verified',
                points_deducted=20
            )
            
            profile = instance.user.userprofile
            profile.deduct_credit(20, f'预约未到 - {instance.booking_date} {instance.start_time}', instance)


class VolunteerApplication(models.Model):
    """志愿者申请表 """
    STATUS_CHOICES = [
        ('pending', '待审核'),
        ('approved', '已通过'),
        ('rejected', '已驳回'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='申请用户')
    real_name = models.CharField(max_length=50, verbose_name='真实姓名')
    student_id = models.CharField(max_length=20, verbose_name='学号')
    department = models.CharField(max_length=100, verbose_name='院系')
    phone = models.CharField(max_length=15, verbose_name='联系电话')
    
    motivation = models.TextField('申请理由', help_text='请说明为什么想成为志愿者')
    experience = models.TextField('相关经历', blank=True, help_text='是否有过志愿服务经历')
    available_time = models.CharField('可服务时间', max_length=200, help_text='例如：周一至周五晚上，周末全天')
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name='状态')
    admin_notes = models.TextField('审核意见', blank=True)
    processed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='processed_applications', verbose_name='审核人'
    )
    processed_at = models.DateTimeField(null=True, blank=True, verbose_name='审核时间')
    
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='申请时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')
    
    class Meta:
        verbose_name = '志愿者申请'
        verbose_name_plural = '志愿者申请管理'
        ordering = ['-created_at']
        default_permissions = ()
        permissions = [
            ('add_volunteerapplication', '可以添加志愿者申请'),
            ('change_volunteerapplication', '可以修改志愿者申请'),
            ('delete_volunteerapplication', '可以删除志愿者申请'),
            ('view_volunteerapplication', '可以查看志愿者申请'),
        ]
    
    def __str__(self):
        return f"{self.user.username} - {self.get_status_display()}"
    
    def get_status_badge(self):
        """获取状态徽章CSS类"""
        badges = {
            'pending': 'bg-warning',
            'approved': 'bg-success',
            'rejected': 'bg-danger',
        }
        return badges.get(self.status, 'bg-secondary')


class VolunteerShift(models.Model):
    """志愿者值班表"""
    SHIFT_STATUS = [
        ('scheduled', '已安排'),
        ('checked_in', '已签到'),
        ('checked_out', '已签退'),
        ('cancelled', '已取消'),
    ]
    
    volunteer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='shifts', verbose_name='志愿者')
    study_room = models.ForeignKey(StudyRoom, on_delete=models.CASCADE, verbose_name='值班自习室')
    shift_date = models.DateField(verbose_name='值班日期')
    start_time = models.TimeField(verbose_name='开始时间')
    end_time = models.TimeField(verbose_name='结束时间')
    status = models.CharField(max_length=20, choices=SHIFT_STATUS, default='scheduled', verbose_name='状态')
    
    check_in_time = models.DateTimeField(null=True, blank=True, verbose_name='签到时间')
    check_out_time = models.DateTimeField(null=True, blank=True, verbose_name='签退时间')
    
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_shifts', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    
    class Meta:
        verbose_name = '志愿者值班'
        verbose_name_plural = '志愿者值班管理'
        ordering = ['-shift_date', '-start_time']
    
    def __str__(self):
        return f"{self.volunteer.username} - {self.shift_date} {self.start_time}-{self.end_time}"
    
    @property
    def duration_hours(self):
        """计算值班时长（小时）"""
        from datetime import datetime
        start = datetime.combine(self.shift_date, self.start_time)
        end = datetime.combine(self.shift_date, self.end_time)
        return (end - start).total_seconds() / 3600
    
    def check_in(self):
        """值班签到"""
        from django.utils import timezone
        self.check_in_time = timezone.now()
        self.status = 'checked_in'
        self.save()
    
    def check_out(self):
        """值班签退 - 自动增加志愿服务时长和信用分"""
        from django.utils import timezone
        self.check_out_time = timezone.now()
        self.status = 'checked_out'
        self.save()
        
        # 签退后奖励信用分和志愿服务时长
        profile = self.volunteer.userprofile
        profile.add_credit(15, f'志愿服务 - {self.shift_date} {self.start_time}-{self.end_time}', None)
        profile.volunteer_hours += self.duration_hours
        profile.save()