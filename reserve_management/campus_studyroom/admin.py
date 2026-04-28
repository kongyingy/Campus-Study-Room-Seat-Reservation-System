from datetime import timezone
from django.contrib.admin import AdminSite
from django.contrib.auth.models import User, Group
from django.utils.translation import gettext_lazy as _
from django.utils.html import format_html
from django.urls import path, reverse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib import admin
from django.db import models
from django.db.models import Count
from .models import (
    StudyRoom, Seat, UserProfile, Booking, CheckinRecord,
    ViolationReport, VolunteerApplication, CreditLog, VolunteerShift
)
from django import forms
from django.contrib.admin import widgets
from datetime import datetime
import sys



# ==================== 自定义 AdminSite ====================
class CustomAdminSite(AdminSite):
    site_header = '校园自习室管理系统'
    site_title = '校园自习室管理系统'
    index_title = '管理后台'
    
    def get_app_list(self, request):
        """
        自定义应用列表顺序
        """
        app_list = super().get_app_list(request)
        
        model_order = [
            'UserProfile',      
            'StudyRoom',      
            'Seat',            
            'Booking',         
            'CheckinRecord',    
            'ViolationReport', 
            'CreditLog',        
            'VolunteerApplication', 
            'VolunteerShift',
        ]
        
        for app in app_list:
            if app['app_label'] == 'campus_studyroom':
                models = app['models']
                models.sort(key=lambda x: model_order.index(x['object_name']) 
                            if x['object_name'] in model_order else 999)
                app['models'] = models
                break
        
        return app_list


admin_site = CustomAdminSite(name='myadmin')

admin_site.register(User)
admin_site.register(Group)

# ==================== 1. 用户资料管理 ====================
@admin.register(UserProfile, site=admin_site)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'real_name', 'student_id', 'role', 'school', 'department', 
                    'approved', 'credit_score', 'ban_count', 'permanent_ban', 'consecutive_login_days', 'user_info')
    list_filter = ('role', 'school', 'approved', 'permanent_ban')
    search_fields = ('user__username', 'real_name', 'student_id')
    readonly_fields = ('age', 'credit_score', 'total_violations', 'successful_reports', 
                      'consecutive_login_days', 'last_login_date', 'ban_count')
    list_editable = ('role', 'approved')
    
    fieldsets = (
        ('基本信息', {
            'fields': ('user', 'real_name', 'gender', 'birth_date', 'age')
        }),
        ('学校信息', {
            'fields': ('school', 'student_id', 'department', 'major', 'class_name', 'admission_year')
        }),
        ('联系信息', {
            'fields': ('phone', 'email')
        }),
        ('系统信息', {
            'fields': ('role', 'approved', 'credit_score', 'total_violations', 'successful_reports')
        }),
        ('封禁信息', {
            'fields': ('ban_count', 'permanent_ban', 'ban_until', 'ban_reason'),
            'classes': ('collapse',),
        }),
        ('连续使用信息', {
            'fields': ('consecutive_login_days', 'last_login_date', 'consecutive_days', 'last_use_date'),
            'classes': ('collapse',),
            'description': '连续登录天数：每天登录系统累计，中断则重置为1'
        }),
        ('志愿者信息', {
            'fields': ('volunteer_hours', 'volunteer_areas'),
            'classes': ('collapse',),
            'description': '仅对志愿者角色有效'
        }),
    )
    
    actions = ['approve_users', 'reject_users', 'make_volunteer', 'make_student', 'unban_permanent']
    
    def user_info(self, obj):
        user = obj.user
        return format_html(
            '<div>邮箱: {}<br>激活: {}<br>加入: {}</div>',
            user.email,
            '✅' if user.is_active else '❌',
            user.date_joined.strftime('%Y-%m-%d')
        )
    user_info.short_description = '账户信息'
    
    def approve_users(self, request, queryset):
        updated = queryset.update(approved=True)
        self.message_user(request, f'✅ {updated} 个用户已批准')
    approve_users.short_description = "批准选中的用户"
    
    def reject_users(self, request, queryset):
        updated = queryset.update(approved=False)
        self.message_user(request, f'❌ {updated} 个用户已拒绝')
    reject_users.short_description = "拒绝选中的用户"
    
    def make_volunteer(self, request, queryset):
        updated = queryset.update(role='volunteer')
        self.message_user(request, f'🔄 {updated} 个用户已设为志愿者')
    make_volunteer.short_description = "设为志愿者"
    
    def make_student(self, request, queryset):
        updated = queryset.update(role='student')
        self.message_user(request, f'🔄 {updated} 个用户已设为学生')
    make_student.short_description = "设为学生"
    
    def unban_permanent(self, request, queryset):
        """手动解禁永久封禁用户"""
        count = 0
        for profile in queryset:
            if profile.permanent_ban:
                old_score = profile.credit_score
                profile.permanent_ban = False
                profile.credit_score = 20
                profile.ban_until = None
                profile.ban_reason = f'管理员手动解禁（原累计封禁{profile.ban_count}次）'
                profile.save()
                
                CreditLog.objects.create(
                    user=profile.user,
                    points_change=20 - old_score,
                    reason=f'管理员手动解禁永久封禁，恢复信用分至20分',
                    old_score=old_score,
                    new_score=20,
                    booking=None
                )
                count += 1
        self.message_user(request, f'✅ 已解禁 {count} 个永久封禁用户')
    unban_permanent.short_description = "解禁选中的永久封禁用户"

# ==================== 2. 自习室管理 ====================
@admin.register(StudyRoom, site=admin_site)
class StudyRoomAdmin(admin.ModelAdmin):
    list_display = (
        'name', 'location', 'is_active', 'capacity', 'allow_virtual_checkin',
        'location_status_with_coords', 'virtual_checkin_status',  'location_actions'
    )
    search_fields = ('name', 'location')
    list_filter = ('location', 'is_active', 'allow_virtual_checkin')
    list_editable = ('allow_virtual_checkin',)
    list_per_page = 25
    
    def location_status_with_coords(self, obj):
        """显示位置状态和坐标"""
        if obj.latitude and obj.longitude:
            return format_html(
                '<div style="min-width: 200px;">'
                '<span style="color: #28a745; font-weight: bold;">✓ 已设置</span><br>'
                '<small style="color: #666;">{}°N, {}°E</small><br>'
                '<small>半径: {}米</small>'
                '</div>',
                round(obj.latitude, 6), round(obj.longitude, 6), obj.checkin_radius
            )
        return format_html(
            '<span style="color: #dc3545; font-weight: bold;">✗ 未设置</span>'
        )
    location_status_with_coords.short_description = '位置信息'
    
    def location_actions(self, obj):
        """位置管理操作按钮"""
        change_url = reverse('admin:campus_studyroom_studyroom_change', args=[obj.id])
        location_url = reverse('admin:update_studyroom_location', args=[obj.id])
        bulk_create_url = reverse('admin:bulk_create_seats', args=[obj.id])
        
        return format_html(
            '<div style="white-space: nowrap;">'
            '<a href="{}" class="button" style="padding: 3px 8px; margin-right: 5px;">'
            '<i class="fas fa-edit"></i> 编辑</a>'
            '<a href="{}" class="button" style="padding: 3px 8px; background-color: #17a2b8;">'
            '<i class="fas fa-map-marker-alt"></i> 位置</a>'
            '<a href="{}" class="button" style="padding: 3px 8px; background-color: #28a745;">'
            '<i class="fas fa-plus-circle"></i> 批量创建座位</a>'
            '</div>',
            change_url, location_url, bulk_create_url
        )
    location_actions.short_description = '操作'
    

    def virtual_checkin_status(self, obj):
        """虚拟签到状态"""
        if obj.allow_virtual_checkin:
            strategy_map = {
                'fixed_nearby': '固定附近',
                'random_nearby': '随机附近',
                'radius_offset': '半径偏移',
                'manual_input': '手动输入',
                'random_in_radius': '半径内随机',
                'exact_location': '精确位置'
            }
            strategy_text = strategy_map.get(obj.virtual_position_strategy, '未知')
            
            return format_html(
                '<div style="min-width: 120px;">'
                '<span style="color: #17a2b8; font-weight: bold;">'
                '<i class="fas fa-magic"></i> 允许</span><br>'
                '<small style="color: #666;">{}</small>'
                '</div>',
                strategy_text
            )
        return format_html(
            '<span style="color: #6c757d;"><i class="fas fa-times"></i> 禁用</span>'
        )
    virtual_checkin_status.short_description = '虚拟签到'
    
    fieldsets = (
        ('基本信息', {
            'fields': ('name', 'location', 'description', 'is_active')
        }),
        ('时间设置', {
            'fields': ('open_time', 'close_time')
        }),
        ('容量设置', {
            'fields': ('capacity',),
            'description': '座位容量管理，设置为0表示无限制'
        }),
        ('位置签到设置', {
            'fields': ('latitude', 'longitude', 'checkin_radius'),
            'description': '设置自习室实际地理坐标（供用户实际签到使用）'
        }),
        ('虚拟签到设置（开发测试用）', {
            'fields': ('allow_virtual_checkin', 'virtual_position_strategy'),
            'description': '开发测试期间使用的虚拟签到设置'
        }),
    )
    
    actions = [
        'enable_virtual_checkin', 'disable_virtual_checkin',
        'set_default_location', 'batch_update_locations',
        'close_studyrooms', 'open_studyrooms'
    ]
    
    def enable_virtual_checkin(self, request, queryset):
        updated = queryset.update(allow_virtual_checkin=True)
        self.message_user(request, f'已为 {updated} 个自习室启用虚拟签到')
    enable_virtual_checkin.short_description = "启用虚拟签到"
    
    def disable_virtual_checkin(self, request, queryset):
        updated = queryset.update(allow_virtual_checkin=False)
        self.message_user(request, f'已为 {updated} 个自习室禁用虚拟签到')
    disable_virtual_checkin.short_description = "禁用虚拟签到"
    
    def close_studyrooms(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f'已关闭 {updated} 个自习室，座位将无法预约')
    close_studyrooms.short_description = "关闭自习室（禁止预约）"
    
    def open_studyrooms(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f'已开放 {updated} 个自习室')
    open_studyrooms.short_description = "开放自习室"
    
    def batch_update_locations(self, request, queryset):
        selected_ids = list(queryset.values_list('id', flat=True))
        request.session['batch_update_studyroom_ids'] = selected_ids
        url = reverse('admin:batch_update_locations')
        return redirect(url)
    batch_update_locations.short_description = "批量更新位置"
    
    def set_default_location(self, request, queryset):
        updated = queryset.update(
            latitude=30.123456,
            longitude=114.567890,
            checkin_radius=100
        )
        self.message_user(request, f'已为 {updated} 个自习室设置默认位置')
    set_default_location.short_description = "设置示例位置"
    
    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('<int:studyroom_id>/bulk-create-seats/',
                self.admin_site.admin_view(self.bulk_create_seats_view),
                name='bulk_create_seats'),
            path('locations/',
                self.admin_site.admin_view(self.location_manager_view),
                name='manage_locations'),
            path('location/<int:studyroom_id>/update/',
                self.admin_site.admin_view(self.update_location_view),
                name='update_studyroom_location'),
            path('location/batch-update/',
                self.admin_site.admin_view(self.batch_update_view),
                name='batch_update_locations'),
            path('location/import/',
                self.admin_site.admin_view(self.import_locations_view),
                name='import_locations'),
        ]
        return custom_urls + urls
    
    def bulk_create_seats_view(self, request, studyroom_id):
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
                            messages.error(
                                request, 
                                f'创建失败：自习室容量上限为 {capacity} 个座位，'
                                f'您尝试创建 {new_seats_count} 个座位，超出容量 {new_seats_count - capacity} 个。'
                                f'请减少行数或列数后重试。'
                            )
                            return redirect(f'/admin/campus_studyroom/seat/?study_room__id__exact={studyroom.id}')
                    else:
                        total_after_create = current_seats_count + new_seats_count
                        if total_after_create > capacity:
                            messages.error(
                                request,
                                f'创建失败：当前已有 {current_seats_count} 个座位，'
                                f'容量上限为 {capacity} 个座位，'
                                f'您尝试再创建 {new_seats_count} 个座位，'
                                f'将超出容量 {total_after_create - capacity} 个。\n'
                                f'建议：勾选“清空现有座位”后重试，或减少创建数量。'
                            )
                            return redirect(f'/admin/campus_studyroom/seat/?study_room__id__exact={studyroom.id}')
                if clear_existing:
                    deleted_count = Seat.objects.filter(study_room=studyroom).delete()[0]
                    messages.info(request, f'已清空自习室 {studyroom.name} 的 {deleted_count} 个座位')
                    current_seats_count = 0  
                
                created_count = 0
                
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
                
                if capacity > 0:
                    final_count = Seat.objects.filter(study_room=studyroom).count()
                    if final_count > capacity:
                        messages.warning(
                            request,
                            f'⚠️ 警告：当前座位总数 {final_count} 已超过容量上限 {capacity} 个。'
                            f'建议立即删除多余座位。'
                        )
                    else:
                        messages.success(
                            request,
                            f'✅ 成功为自习室 {studyroom.name} 批量创建 {created_count} 个座位！\n'
                            f'布局：{rows}行 × {cols}列，当前座位总数：{final_count}/{capacity}'
                        )
                else:
                    messages.success(
                        request,
                        f'✅ 成功为自习室 {studyroom.name} 批量创建 {created_count} 个座位！\n'
                        f'布局：{rows}行 × {cols}列（容量无限制）'
                    )
                
                return redirect(f'/admin/campus_studyroom/seat/?study_room__id__exact={studyroom.id}')
                
            except ValueError as e:
                messages.error(request, '请输入有效的数字！')
            except Exception as e:
                messages.error(request, f'创建座位时出错：{str(e)}')
        
        existing_seats = Seat.objects.filter(study_room=studyroom)
        current_count = existing_seats.count()
        capacity = studyroom.capacity
        
        is_full = capacity > 0 and current_count >= capacity
        remaining_capacity = (capacity - current_count) if capacity > 0 else float('inf')
        
        context = dict(
            self.admin_site.each_context(request),
            studyroom=studyroom,
            existing_seats_count=current_count,
            capacity=capacity,
            is_full=is_full,
            remaining_capacity=remaining_capacity if remaining_capacity != float('inf') else '无限制',
            title=f'批量创建座位 - {studyroom.name}',
            opts=self.model._meta,
        )
        return render(request, 'campus_studyroom/admin/bulk_create_seats.html', context)
    
    def location_manager_view(self, request):
        studyrooms = StudyRoom.objects.annotate(seat_count=Count('seats')).order_by('name')
        total_rooms = studyrooms.count()
        rooms_with_location = studyrooms.filter(latitude__isnull=False, longitude__isnull=False).count()
        rooms_without_location = total_rooms - rooms_with_location
        setup_rate = (rooms_with_location / total_rooms * 100) if total_rooms > 0 else 0
        
        selected_ids = request.GET.getlist('selected', [])
        
        if request.method == 'POST':
            selected_ids = request.POST.getlist('selected_ids', [])
            if selected_ids:
                request.session['batch_update_studyroom_ids'] = selected_ids
                messages.info(request, f'已选择 {len(selected_ids)} 个自习室')
        
        context = dict(
            self.admin_site.each_context(request),
            title='自习室位置管理',
            studyrooms=studyrooms,
            total_rooms=total_rooms,
            rooms_with_location=rooms_with_location,
            rooms_without_location=rooms_without_location,
            setup_rate=setup_rate,
            opts=self.model._meta,
            has_permission=True,
            cl=self.get_changelist_instance(request),
            selected_ids=selected_ids,
        )
        return render(request, 'campus_studyroom/admin/locations.html', context)
    
    def update_location_view(self, request, studyroom_id):
        studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
        
        if request.method == 'POST':
            try:
                latitude = request.POST.get('latitude', '').strip()
                longitude = request.POST.get('longitude', '').strip()
                checkin_radius = request.POST.get('checkin_radius', '100')
                allow_virtual = request.POST.get('allow_virtual_checkin') == 'on'
                virtual_strategy = request.POST.get('virtual_position_strategy', 'fixed_nearby')
                
                if latitude and longitude:
                    studyroom.latitude = float(latitude)
                    studyroom.longitude = float(longitude)
                else:
                    studyroom.latitude = None
                    studyroom.longitude = None
                
                studyroom.checkin_radius = float(checkin_radius)
                studyroom.allow_virtual_checkin = allow_virtual
                studyroom.virtual_position_strategy = virtual_strategy
                studyroom.save()
                
                messages.success(request, f'自习室 "{studyroom.name}" 位置信息已更新')
                if request.POST.get('return_to_list') == 'true':
                    return redirect('admin:manage_locations')
                else:
                    return redirect('admin:campus_studyroom_studyroom_changelist')
            except ValueError as e:
                messages.error(request, f'输入格式错误: {str(e)}')
        
        context = dict(
            self.admin_site.each_context(request),
            title=f'设置位置 - {studyroom.name}',
            studyroom=studyroom,
            opts=self.model._meta,
        )
        return render(request, 'campus_studyroom/admin/update_location_solved.html', context)
    
    def batch_update_view(self, request):
        selected_ids = request.GET.getlist('selected', [])
        if not selected_ids:
            selected_ids = request.session.get('batch_update_studyroom_ids', [])
        studyrooms = StudyRoom.objects.filter(id__in=selected_ids)
        
        if request.method == 'POST':
            try:
                latitude = request.POST.get('latitude', '').strip()
                longitude = request.POST.get('longitude', '').strip()
                checkin_radius = request.POST.get('checkin_radius', '100')
                allow_virtual = request.POST.get('allow_virtual_checkin') == 'on'
                virtual_strategy = request.POST.get('virtual_position_strategy', 'fixed_nearby')
                
                update_data = {
                    'checkin_radius': float(checkin_radius),
                    'allow_virtual_checkin': allow_virtual,
                    'virtual_position_strategy': virtual_strategy,
                }
                if latitude and longitude:
                    update_data['latitude'] = float(latitude)
                    update_data['longitude'] = float(longitude)
                
                updated_count = studyrooms.update(**update_data)
                messages.success(request, f'已批量更新 {updated_count} 个自习室的位置设置')
                
                if 'batch_update_studyroom_ids' in request.session:
                    del request.session['batch_update_studyroom_ids']
                return redirect('admin:manage_locations')
            except ValueError as e:
                messages.error(request, f'输入格式错误: {str(e)}')
        
        context = dict(
            self.admin_site.each_context(request),
            title='批量更新位置',
            studyrooms=studyrooms,
            selected_count=len(selected_ids),
            opts=self.model._meta,
        )
        return render(request, 'campus_studyroom/admin/batch_update_location.html', context)
    
    def import_locations_view(self, request):
        if request.method == 'POST' and request.FILES.get('locations_file'):
            messages.info(request, '位置数据导入功能开发中...')
            return redirect('admin:manage_locations')
        
        context = dict(
            self.admin_site.each_context(request),
            title='导入位置数据',
            opts=self.model._meta,
        )
        return render(request, 'campus_studyroom/admin/import_locations.html', context)
    
    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context['location_manager_url'] = reverse('admin:manage_locations')
        extra_context['show_location_manager'] = True
        extra_context['quick_links'] = [
            {
                'name': '位置管理',
                'url': reverse('admin:manage_locations'),
                'icon': 'fas fa-map-marked-alt',
                'color': '#17a2b8',
                'description': '管理所有自习室的位置坐标'
            },
            {
                'name': '批量更新位置',
                'url': reverse('admin:batch_update_locations'),
                'icon': 'fas fa-edit',
                'color': '#28a745',
                'description': '批量更新多个自习室位置'
            },
            {
                'name': '签到记录',
                'url': '/admin/campus_studyroom/checkinrecord/',
                'icon': 'fas fa-clipboard-check',
                'color': '#fd7e14',
                'description': '查看所有签到记录'
            }
        ]
        return super().changelist_view(request, extra_context=extra_context)


# ==================== 3. 座位管理 ====================
@admin.register(Seat, site=admin_site)
class SeatAdmin(admin.ModelAdmin):
    list_display = ('seat_number', 'study_room', 'status', 'row', 'column', 'position_display')
    list_filter = ('study_room', 'status')
    search_fields = ('seat_number', 'study_room__name')
    actions = ['mark_as_available', 'mark_as_occupied', 'mark_as_maintenance']
    
    def position_display(self, obj):
        return format_html('第{}行第{}列', obj.row, obj.column)
    position_display.short_description = '位置'
    
    def mark_as_available(self, request, queryset):
        updated = queryset.update(status='available')
        self.message_user(request, f'{updated} 个座位已标记为可用')
    mark_as_available.short_description = "标记为可用"
    
    def mark_as_occupied(self, request, queryset):
        updated = queryset.update(status='occupied')
        self.message_user(request, f'{updated} 个座位已标记为占用')
    mark_as_occupied.short_description = "标记为占用"
    
    def mark_as_maintenance(self, request, queryset):
        updated = queryset.update(status='maintenance')
        self.message_user(request, f'{updated} 个座位已标记为维修')
    mark_as_maintenance.short_description = "标记为维修"


# ==================== 4. 预约记录管理 ====================
@admin.register(Booking, site=admin_site)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('user', 'seat', 'study_room', 'booking_date', 'start_time', 'end_time', 'status', 'duration')
    list_filter = ('status', 'booking_date', 'study_room')
    search_fields = ('user__username', 'seat__seat_number')
    date_hierarchy = 'booking_date'
    actions = ['cancel_bookings', 'complete_bookings']
    
    def duration(self, obj):
        if obj.start_time and obj.end_time:
            hours = (obj.end_time.hour - obj.start_time.hour) + \
                   (obj.end_time.minute - obj.start_time.minute) / 60
            return f"{hours:.1f}小时"
        return "N/A"
    duration.short_description = '时长'
    
    def cancel_bookings(self, request, queryset):
        updated = queryset.update(status='cancelled')
        self.message_user(request, f'{updated} 个预约已取消')
    cancel_bookings.short_description = "取消预约"
    
    def complete_bookings(self, request, queryset):
        updated = queryset.update(status='completed')
        self.message_user(request, f'{updated} 个预约已完成')
    complete_bookings.short_description = "标记完成"


# ==================== 5. 签到记录管理 ====================
@admin.register(CheckinRecord, site=admin_site)
class CheckinRecordAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'studyroom', 'checkin_time', 'checkin_type', 'is_success', 'distance_display')
    list_filter = ('checkin_type', 'is_success', 'checkin_time')
    search_fields = ('user__username', 'studyroom__name', 'notes')
    readonly_fields = ('checkin_time',)
    
    fieldsets = (
        ('基本信息', {
            'fields': ('booking', 'user', 'studyroom', 'checkin_time')
        }),
        ('位置信息', {
            'fields': ('checkin_latitude', 'checkin_longitude', 'notes')
        }),
        ('签到详情', {
            'fields': ('checkin_type', 'virtual_position_strategy', 'is_success')
        }),
    )
    
    def distance_display(self, obj):
        distance = obj.calculate_distance()
        if distance is None:
            return '-'
        if obj.checkin_type == 'virtual':
            return format_html('<span style="color: #17a2b8;"><i class="fas fa-magic"></i> 虚拟</span>')
        room_radius = obj.studyroom.checkin_radius
        if distance <= room_radius:
            return format_html('<span style="color: #28a745;">{}米</span>', round(distance, 1))
        else:
            return format_html('<span style="color: #dc3545;">{}米</span>', round(distance, 1))
    distance_display.short_description = '距离/类型'
    
    def has_add_permission(self, request):
        return False


# ==================== 6. 违规举报管理 ====================
@admin.register(ViolationReport, site=admin_site)
class ViolationReportAdmin(admin.ModelAdmin):
    list_display = ('id', 'reporter', 'offender', 'violation_type', 'status', 'created_at')
    list_filter = ('status', 'violation_type', 'created_at')
    search_fields = ('reporter__username', 'offender__username', 'description')
    date_hierarchy = 'created_at'
    readonly_fields = ('created_at', 'processed_at')
    
    fieldsets = (
        ('举报信息', {
            'fields': ('reporter', 'offender', 'booking', 'violation_type', 'description')
        }),
        ('证据材料', {
            'fields': ('evidence',),
            'classes': ('collapse',),
        }),
        ('处理状态', {
            'fields': ('status', 'processed_by', 'processed_at', 'points_deducted', 'admin_notes'),
        }),
    )
    
    actions = ['mark_as_verified', 'mark_as_rejected']
    
    def mark_as_verified(self, request, queryset):
        updated = queryset.update(status='verified')
        self.message_user(request, f'{updated} 条举报已标记为已核实')
    mark_as_verified.short_description = "标记为已核实"
    
    def mark_as_rejected(self, request, queryset):
        updated = queryset.update(status='rejected')
        self.message_user(request, f'{updated} 条举报已标记为已驳回')
    mark_as_rejected.short_description = "标记为已驳回"


# ==================== 7. 信用分变动日志管理 ====================
class UserFilter(admin.SimpleListFilter):
    title = '用户'
    parameter_name = 'user'
    
    def lookups(self, request, model_admin):
        users = User.objects.filter(creditlog__isnull=False).distinct().order_by('username')
        return [(user.id, user.username) for user in users]
    
    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(user_id=self.value())
        return queryset

@admin.register(CreditLog, site=admin_site)
class CreditLogAdmin(admin.ModelAdmin):
    list_display = ('user', 'points_change', 'reason', 'new_score', 'created_at')
    list_filter = ('created_at', UserFilter)  # 添加用户筛选器
    search_fields = ('user__username', 'reason')
    readonly_fields = ('created_at',)
    date_hierarchy = 'created_at'
    
    fieldsets = (
        ('基本信息', {
            'fields': ('user', 'points_change', 'reason', 'old_score', 'new_score')
        }),
        ('关联信息', {
            'fields': ('booking',),
            'classes': ('collapse',)
        }),
        ('时间信息', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('user', 'booking')
# ==================== 8. 志愿者申请管理 ====================
@admin.register(VolunteerApplication, site=admin_site)
class VolunteerApplicationAdmin(admin.ModelAdmin):
    list_display = ('user', 'real_name', 'student_id', 'department', 'status', 'created_at', 'processed_at')
    list_filter = ('status', 'created_at')
    search_fields = ('user__username', 'real_name', 'student_id', 'phone')
    readonly_fields = ('created_at', 'updated_at')
    
    fieldsets = (
        ('申请人信息', {
            'fields': ('user', 'real_name', 'student_id', 'department', 'phone')
        }),
        ('申请内容', {
            'fields': ('motivation', 'experience', 'available_time')
        }),
        ('审核信息', {
            'fields': ('status', 'admin_notes', 'processed_by', 'processed_at'),
            'classes': ('collapse',)
        }),
        ('时间信息', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    actions = ['approve_applications', 'reject_applications']
    
    def approve_applications(self, request, queryset):
        from django.utils import timezone
        
        for app in queryset.filter(status='pending'):
            app.status = 'approved'
            app.processed_by = request.user
            app.processed_at = timezone.now()
            app.save()
            profile = app.user.userprofile
            profile.role = 'volunteer'
            profile.save()
        
        self.message_user(request, f'已通过 {queryset.filter(status="approved").count()} 个申请')
    approve_applications.short_description = '通过选中的申请'
    
    def reject_applications(self, request, queryset):
        from django.utils import timezone
        
        for app in queryset.filter(status='pending'):
            app.status = 'rejected'
            app.processed_by = request.user
            app.processed_at = timezone.now()
            app.save()
        
        self.message_user(request, f'已驳回 {queryset.filter(status="rejected").count()} 个申请')
    reject_applications.short_description = '驳回选中的申请'



# ==================== 9. 志愿者值班管理 ====================
class VolunteerShiftForm(forms.ModelForm):
    """志愿者值班表单 - 自定义时间选择"""
    
    HOUR_CHOICES = [(f"{i:02d}", f"{i:02d}时") for i in range(0, 24)]
    MINUTE_CHOICES = [(f"{i:02d}", f"{i:02d}分") for i in range(0, 60, 15)]
    
    start_hour = forms.ChoiceField(choices=HOUR_CHOICES, label='开始小时', required=True)
    start_minute = forms.ChoiceField(choices=MINUTE_CHOICES, label='开始分钟', required=True)
    end_hour = forms.ChoiceField(choices=HOUR_CHOICES, label='结束小时', required=True)
    end_minute = forms.ChoiceField(choices=MINUTE_CHOICES, label='结束分钟', required=True)
    
    shift_date = forms.DateField(
        label='值班日期',
        widget=forms.TextInput(attrs={'type': 'date', 'placeholder': 'YYYY-MM-DD'}),
        required=True
    )
    check_in_time = forms.DateTimeField(
        label='签到时间',
        widget=forms.TextInput(attrs={'type': 'datetime-local'}),
        required=False
    )
    check_out_time = forms.DateTimeField(
        label='签退时间',
        widget=forms.TextInput(attrs={'type': 'datetime-local'}),
        required=False
    )
    
    class Meta:
        model = VolunteerShift
        fields = '__all__'
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        

        from django.contrib.auth.models import User
        self.fields['volunteer'].queryset = User.objects.filter(
            userprofile__role='volunteer',
            userprofile__approved=True,
            is_active=True
        )

        
        if self.instance and self.instance.start_time:
            self.initial['start_hour'] = f"{self.instance.start_time.hour:02d}"
            self.initial['start_minute'] = f"{self.instance.start_time.minute:02d}"
            self.initial['end_hour'] = f"{self.instance.end_time.hour:02d}"
            self.initial['end_minute'] = f"{self.instance.end_time.minute:02d}"
        
        if self.instance and self.instance.shift_date:
            self.initial['shift_date'] = self.instance.shift_date.strftime('%Y-%m-%d')
        if self.instance and self.instance.check_in_time:
            self.initial['check_in_time'] = self.instance.check_in_time.strftime('%Y-%m-%dT%H:%M')
        if self.instance and self.instance.check_out_time:
            self.initial['check_out_time'] = self.instance.check_out_time.strftime('%Y-%m-%dT%H:%M')
    
    def clean_shift_date(self):
        shift_date = self.cleaned_data.get('shift_date')
        if shift_date:
            if isinstance(shift_date, str):
                try:
                    return datetime.strptime(shift_date, '%Y-%m-%d').date()
                except ValueError:
                    raise forms.ValidationError('日期格式应为 YYYY-MM-DD')
        return shift_date
    
    def clean_check_in_time(self):
        check_in_time = self.cleaned_data.get('check_in_time')
        if check_in_time:
            if isinstance(check_in_time, str):
                try:
                    return datetime.strptime(check_in_time, '%Y-%m-%dT%H:%M')
                except ValueError:
                    try:
                        return datetime.strptime(check_in_time, '%Y-%m-%d %H:%M')
                    except ValueError:
                        raise forms.ValidationError('签到时间格式错误，应为 YYYY-MM-DD HH:MM')
        return check_in_time
    
    def clean_check_out_time(self):
        check_out_time = self.cleaned_data.get('check_out_time')
        if check_out_time:
            if isinstance(check_out_time, str):
                try:
                    return datetime.strptime(check_out_time, '%Y-%m-%dT%H:%M')
                except ValueError:
                    try:
                        return datetime.strptime(check_out_time, '%Y-%m-%d %H:%M')
                    except ValueError:
                        raise forms.ValidationError('签退时间格式错误，应为 YYYY-MM-DD HH:MM')
        return check_out_time
    
    def save(self, commit=True):
        instance = super().save(commit=False)
        start_time_str = f"{self.cleaned_data['start_hour']}:{self.cleaned_data['start_minute']}"
        end_time_str = f"{self.cleaned_data['end_hour']}:{self.cleaned_data['end_minute']}"
        instance.start_time = datetime.strptime(start_time_str, '%H:%M').time()
        instance.end_time = datetime.strptime(end_time_str, '%H:%M').time()
        
        if commit:
            instance.save()
        return instance


@admin.register(VolunteerShift, site=admin_site)
class VolunteerShiftAdmin(admin.ModelAdmin):
    form = VolunteerShiftForm
    list_display = ('volunteer', 'study_room', 'shift_date', 'start_time', 'end_time', 
                    'status', 'check_in_time_display', 'check_out_time_display')
    list_filter = ('status', 'shift_date')
    search_fields = ('volunteer__username', 'study_room__name')
    date_hierarchy = 'shift_date'
    
    fieldsets = (
        ('值班信息', {
            'fields': ('volunteer', 'study_room', 'shift_date', 
                      ('start_hour', 'start_minute'), 
                      ('end_hour', 'end_minute'), 'status')
        }),
        ('签到签退记录（可手动编辑）', {
            'fields': ('check_in_time', 'check_out_time'),
            'description': '如果系统自动记录不准确，可在此手动修改签到/签退时间'
        }),
        ('创建信息', {
            'fields': ('created_by',),
            'classes': ('collapse',),
        }),
    )
    
    readonly_fields = ('created_at',)
    
    def check_in_time_display(self, obj):
        """显示签到时间"""
        if obj.check_in_time:
            return obj.check_in_time.strftime('%Y-%m-%d %H:%M')
        return '-'
    check_in_time_display.short_description = '签到时间'
    
    def check_out_time_display(self, obj):
        """显示签退时间"""
        if obj.check_out_time:
            return obj.check_out_time.strftime('%Y-%m-%d %H:%M')
        return '-'
    check_out_time_display.short_description = '签退时间'
    
    def save_model(self, request, obj, form, change):
        if not obj.created_by:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


__all__ = ['admin_site']