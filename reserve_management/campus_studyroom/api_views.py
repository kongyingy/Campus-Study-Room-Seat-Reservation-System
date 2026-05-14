from pyexpat.errors import messages
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from geopy.distance import geodesic
from campus_studyroom.regular_views import studyroom_list  # For calculating distance between two geo-locations
from .models import StudyRoom, Seat, UserProfile, Payment
from .serializers import SeatSerializer, StudyRoomSerializer, UserProfileSerializer, UserSignupSerializer
from rest_framework.permissions import IsAdminUser
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from django.contrib.auth.models import User
from rest_framework.generics import RetrieveAPIView, DestroyAPIView, CreateAPIView
from django.contrib.auth import authenticate
import logging
import random
from django.core.mail import send_mail

logger = logging.getLogger(__name__)

def calculate_distance(user_location, studyroom_location):
    """计算用户位置与自习室位置之间的距离（公里）"""
    return geodesic(user_location, studyroom_location).km 


# ==================== 用户认证相关API ====================

class SignupAPI(CreateAPIView):
    """用户注册API"""
    serializer_class = UserSignupSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        # 设置用户角色
        role = request.data.get('role', 'student')
        user_profile = user.userprofile
        user_profile.role = role
        user_profile.save()

        # 生成并发送6位验证码
        verification_code = random.randint(100000, 999999)
        user_profile.verification_code = verification_code
        user_profile.save()

        send_mail(
            'StudyRoom Seat Management: Verify Your Account',
            f'Your verification code is {verification_code}',
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
        )

        return Response({"message": "User registered successfully, please verify your email"}, status=status.HTTP_201_CREATED)


class VerifyEmailAPI(APIView):
    """邮箱验证API"""
    def post(self, request):
        email = request.data.get('email')
        code = request.data.get('code')

        try:
            user = User.objects.get(email=email)
            user_profile = user.userprofile

            if str(user_profile.verification_code) == str(code):
                user_profile.is_verified = True
                user_profile.save()
                return Response({"message": "Email verified successfully"}, status=status.HTTP_200_OK)

            return Response({"error": "Invalid verification code"}, status=status.HTTP_400_BAD_REQUEST)

        except User.DoesNotExist:
            return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)


class LoginAPI(APIView):
    """用户登录API"""
    def post(self, request):
        username = request.data.get('username')
        password = request.data.get('password')

        user = authenticate(username=username, password=password)
        if user is None:
            return Response({"error": "Invalid username or password"}, status=status.HTTP_401_UNAUTHORIZED)

        user_profile = user.userprofile

        # 检查邮箱是否已验证
        if not user_profile.is_verified:
            return Response({"error": "Please verify your email before logging in."}, status=status.HTTP_403_FORBIDDEN)

        # 根据角色返回不同响应
        if user_profile.role == 'student':
            return Response({
                "message": "Student login successful",
                "profile": UserProfileSerializer(user_profile).data
            }, status=status.HTTP_200_OK)
        elif user_profile.role == 'admin':
            return Response({
                "message": "Admin login successful",
                "profile": UserProfileSerializer(user_profile).data
            }, status=status.HTTP_200_OK)

        return Response({"error": "Invalid login type"}, status=status.HTTP_400_BAD_REQUEST)


# ==================== 自习室管理API ====================

class CreateStudyRoomAPI(APIView):
    """创建自习室API（仅管理员可以）"""
    permission_classes = [IsAdminUser]

    def post(self, request):
        capacity = request.data.get('capacity', 10)
        image = request.data.get('image') 
        request_data = request.data.copy()
        request_data['capacity'] = capacity  

        serializer = StudyRoomSerializer(data=request_data)
        if serializer.is_valid():
            studyroom = serializer.save(owner=request.user)

            # 设置地理位置和图片
            studyroom.latitude = request.data.get('latitude')
            studyroom.longitude = request.data.get('longitude')
            if image:
                studyroom.image = image
            studyroom.save()

            # 根据容量自动创建座位
            if capacity > 0:
                for seat_number in range(1, capacity + 1):
                    Seat.objects.create(
                        study_room=studyroom, 
                        seat_number=str(seat_number), 
                        is_occupied=False
                    )

            return Response({
                'message': '自习室创建成功',
                'studyroom_id': studyroom.id,
                'capacity': capacity
            }, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class StudyRoomListAPI(APIView):
    """自习室列表API"""
    def get(self, request):
        user_lat = request.query_params.get('lat')  # 用户纬度
        user_lng = request.query_params.get('lng')  # 用户经度

        studyrooms = StudyRoom.objects.all()
        studyroom_data = []

        # 如果提供了用户位置，计算距离并排序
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
            # 无位置信息时，返回基础数据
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

        # 按距离排序
        if user_lat and user_lng:
            studyroom_data.sort(key=lambda x: float(x['distance'].split()[0]))
        
        return Response(studyroom_data)


class UpdateStudyRoomAPI(APIView):
    """更新自习室API """
    permission_classes = [IsAdminUser]

    def put(self, request, studyroom_id):
        studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
        
        # 更新容量时自动处理多余座位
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


class RetrieveStudyRoomAPI(RetrieveAPIView):
    """获取单个自习室详情API"""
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
        return Response({'status': 'StudyRoom deleted'}, status=status.HTTP_204_NO_CONTENT)


# ==================== 用户资料管理API ====================

class UpdateStudentProfileAPI(APIView):
    """更新学生资料API"""
    def put(self, request, user_id):
        user_profile = get_object_or_404(UserProfile, user__id=user_id)
        serializer = UserProfileSerializer(user_profile, data=request.data, partial=True)

        if serializer.is_valid():
            updated_profile = serializer.save()
            # 单独处理地理位置字段
            updated_profile.latitude = request.data.get('latitude', updated_profile.latitude)
            updated_profile.longitude = request.data.get('longitude', updated_profile.longitude)
            updated_profile.save()
            return Response({'message': 'Profile updated successfully'}, status=status.HTTP_200_OK)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class UserProfileAPI(APIView):
    """用户资料API"""
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        """获取所有用户资料（管理员用）"""
        profiles = UserProfile.objects.all()
        serializer = UserProfileSerializer(profiles, many=True)
        return Response(serializer.data)

    def post(self, request, *args, **kwargs):
        """创建用户资料"""
        serializer = UserProfileSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(user=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, *args, **kwargs):
        """更新当前登录用户的资料"""
        try:
            profile = UserProfile.objects.get(user=request.user)
        except UserProfile.DoesNotExist:
            return Response({"error": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)

        serializer = UserProfileSerializer(profile, data=request.data, partial=False)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# ==================== 权限管理API（超级管理员专用）====================

class ApproveUserAPI(APIView):
    """用户审批API"""
    permission_classes = [IsAuthenticated]

    def post(self, request, user_id, *args, **kwargs):
        # 权限检查
        if not (request.user.is_superuser or request.user.is_staff):
            return Response({'error': 'You do not have permission to approve users.'}, status=status.HTTP_403_FORBIDDEN)

        user_profile = get_object_or_404(UserProfile, id=user_id)
        user_profile.approved = True
        user_profile.save()
        return Response({'status': 'User approved'}, status=status.HTTP_200_OK)


class AssignRoleAPI(APIView):
    """角色分配API"""
    permission_classes = [IsAuthenticated]

    def post(self, request, user_id, *args, **kwargs):
        # 获取请求者的用户资料
        try:
            user_profile_requesting = request.user.userprofile
        except UserProfile.DoesNotExist:
            return Response({'error': 'User profile not found for the requesting user.'}, status=status.HTTP_404_NOT_FOUND)

        # 只有超级管理员可以分配角色
        if user_profile_requesting.role != 'superadmin':
            return Response({'error': 'You do not have permission to assign roles.'}, status=status.HTTP_403_FORBIDDEN)

        user_profile = get_object_or_404(UserProfile, id=user_id)

        role = request.data.get('role')
        studyroom_id = request.data.get('studyroom_id')  

        # 验证角色
        if not role or role not in ['superadmin', 'admin', 'student']:
            return Response({'error': 'Invalid or missing role.'}, status=status.HTTP_400_BAD_REQUEST)

        # 如果提供了自习室ID，关联到该自习室
        if studyroom_id:
            studyroom = get_object_or_404(StudyRoom, id=studyroom_id)
            user_profile.study_room = studyroom

        user_profile.role = role
        user_profile.save()

        return Response({'status': f'Role {role} assigned to user {user_profile.user.username}'}, status=status.HTTP_200_OK)