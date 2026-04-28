from django.urls import path, include
from django.contrib.auth import views as auth_views
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from . import views
from .views import (
    SignupAPI, LoginAPI, StudyRoomListAPI, SeatAvailabilityAPI,
    UserProfileAPI, CreateStudyRoomAPI, RetrieveStudyRoomAPI,
    UpdateStudyRoomAPI, DeleteStudyRoomAPI, ApproveUserAPI
)

urlpatterns = [
    # ============ 普通网页视图 ============  
    path('', views.home, name='home'),   
    # 用户认证
    path('login/', views.user_login, name='user_login'),
    path('logout/', views.user_logout, name='user_logout'),
    path('register/', views.user_register, name='user_register'),
    
    # 用户相关
    path('profile/', views.user_profile, name='user_profile'),
    path('profile/view/', views.profile_view, name='profile_view'),
    path('dashboard/', views.user_dashboard, name='user_dashboard'),
    
    #角色特定首页
    path('student/dashboard/', views.student_dashboard, name='student_dashboard'),
    path('volunteer/dashboard/', views.student_dashboard, name='volunteer_dashboard'),
    
    # 举报中心 
    path('report-center/', views.report_center, name='report_center'),
    path('report-center/submit/', views.submit_report_page, name='submit_report_page'),
    path('report-center/pending/', views.pending_reports, name='pending_reports'),
    path('my-reports/', views.my_reports, name='my_reports'),
    path('submit-report/', views.submit_violation_report, name='submit_violation_report'),
    path('report/processed/', views.processed_reports, name='processed_reports'),
    
    # 自习室相关
    path('studyrooms/', views.studyroom_list, name='studyroom_list'),
    path('studyroom/<int:studyroom_id>/', views.seat_availability, name='seat_availability'),
    path('studyroom/<int:studyroom_id>/real-time/', views.real_time_status, name='real_time_status'),
    
    # 预约相关URL
    path('studyroom/<int:studyroom_id>/select-seat/', views.select_seat, name='select_seat'),
    path('seat/<int:seat_id>/book/', views.book_seat, name='book_seat'),
    path('booking/<int:booking_id>/cancel/', views.cancel_booking, name='cancel_booking'),
    path('booking/<int:booking_id>/check-in/', views.check_in, name='check_in'),
    path('booking/<int:booking_id>/check-out/', views.check_out, name='check_out'),
    path('booking/list/', views.booking_list, name='booking_list'),
    path('booking/<int:booking_id>/checkin-history/', views.checkin_history, name='checkin_history'),
    path('booking/<int:booking_id>/temp-leave/', views.temp_leave, name='temp_leave'),
    path('booking/<int:booking_id>/return-from-leave/', views.return_from_leave, name='return_from_leave'),
    path('api/seat-map/<int:studyroom_id>/', views.get_seats_ajax, name='get_seats_ajax'),
    path('credit/logs/', views.credit_logs, name='credit_logs'),

    # 志愿者相关
    path('volunteer/check-list/', views.volunteer_check_list, name='volunteer_check_list'),
    path('apply-volunteer/', views.apply_volunteer, name='apply_volunteer'),
    path('my-applications/', views.my_applications, name='my_applications'),
    path('volunteer/shifts/', views.volunteer_shifts, name='volunteer_shifts'),
    path('volunteer/shift/<int:shift_id>/checkin/', views.volunteer_shift_checkin, name='volunteer_shift_checkin'),
    path('volunteer/shift/<int:shift_id>/checkout/', views.volunteer_shift_checkout, name='volunteer_shift_checkout'),


    # ============ 管理员视图 ============
    path('manage/create-admin/', views.create_admin_user, name='create_admin_user'),
    path('manage/update-admin/<int:admin_id>/', views.update_admin_user, name='update_admin_user'),
    path('manage/delete-admin/<int:admin_id>/', views.delete_admin_user, name='delete_admin_user'),
    path('manage/approve/<int:user_id>/', views.approve_user, name='approve_user'),
    
    # 管理员举报处理
    path('manage/process-report/<int:report_id>/', views.process_violation_report, name='process_violation_report'),
    
    # 自习室管理
    path('manage/studyroom/create/', views.create_studyroom, name='create_studyroom'),
    path('manage/studyroom/update/<int:studyroom_id>/', views.update_studyroom, name='update_studyroom'),
    path('manage/studyroom/delete/<int:studyroom_id>/', views.delete_studyroom, name='delete_studyroom'),
    
    # 座位批量管理
    path('manage/studyroom/<int:studyroom_id>/', views.studyroom_detail, name='studyroom_detail'),
    path('manage/studyroom/<int:studyroom_id>/bulk-create/', views.bulk_create_seats, name='bulk_create_seats'),
    path('manage/studyroom/<int:studyroom_id>/clear-seats/', views.clear_seats, name='clear_seats'),
    path('manage/studyroom/<int:studyroom_id>/clear-seats/', views.clear_seats, name='clear_seats'),
    # 地理位置管理
    path('manage/locations/', views.manage_locations, name='manage_locations'),
    path('manage/location/<int:studyroom_id>/update/', views.update_studyroom_location, name='update_studyroom_location'),
    
    # 签到记录管理
    path('manage/checkin-records/', views.checkin_records, name='checkin_records'),
    path('manage/checkin-record/<int:record_id>/detail/', views.checkin_record_detail, name='checkin_record_detail'),
    
    # ============ 超级管理员专用视图 ============
    path('super/manage-users/', views.manage_users, name='manage_users'),
    path('super/update-user-role/<int:user_id>/', views.update_user_role, name='update_user_role'),
    
    # ============ API 接口 ============
    # JWT 认证
    path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    
    # 用户认证 API
    path('api/signup/', SignupAPI.as_view(), name='api_signup'),
    path('api/login/', LoginAPI.as_view(), name='api_login'),
    
    # 用户资料 API
    path('api/user-profiles/', UserProfileAPI.as_view(), name='api_user_profile_list'),
    path('api/user-profiles/approve/<int:user_id>/', ApproveUserAPI.as_view(), name='api_approve_user'),
    
    # 自习室 API
    path('api/studyrooms/', StudyRoomListAPI.as_view(), name='api_studyroom_list'),
    path('api/studyroom/<int:studyroom_id>/', RetrieveStudyRoomAPI.as_view(), name='api_retrieve_studyroom'),
    path('api/studyroom/<int:studyroom_id>/seats/', SeatAvailabilityAPI.as_view(), name='api_seat_availability'),
    path('api/studyroom/create/', CreateStudyRoomAPI.as_view(), name='api_create_studyroom'),
    path('api/studyroom/update/<int:studyroom_id>/', UpdateStudyRoomAPI.as_view(), name='api_update_studyroom'),
    path('api/studyroom/delete/<int:studyroom_id>/', DeleteStudyRoomAPI.as_view(), name='api_delete_studyroom'),
    path('get-seats-ajax/<int:studyroom_id>/', views.get_seats_ajax, name='get_seats_ajax'),
    # 签到相关 API
    path('api/booking/<int:booking_id>/checkin/', views.api_booking_checkin, name='api_booking_checkin'),
    path('api/checkin/records/', views.api_user_checkin_records, name='api_checkin_records'),
    
    # 举报相关 API
    path('api/submit-report/', views.api_submit_violation_report, name='api_submit_violation_report'),
    path('api/studyroom/<int:studyroom_id>/seats-list/', views.get_studyroom_seats, name='api_studyroom_seats'),
]

from django.conf import settings
from django.conf.urls.static import static

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)