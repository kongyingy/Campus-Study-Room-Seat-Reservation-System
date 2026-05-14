from django.conf import settings
from rest_framework import serializers
from django.contrib.auth.models import User
from .models import StudyRoom, Seat, UserProfile, Booking
import logging
import random
from django.core.mail import send_mail

logger = logging.getLogger(__name__)

class SeatSerializer(serializers.ModelSerializer):
    """座位模型序列化器"""
    
    class Meta:
        model = Seat
        fields = ['id', 'number', 'status']


class StudyRoomSerializer(serializers.ModelSerializer):
    """自习室模型序列化器"""
    available_seats = serializers.SerializerMethodField() 
    actual_seats = serializers.SerializerMethodField()     
    is_open_now = serializers.SerializerMethodField()      
    
    class Meta:
        model = StudyRoom
        fields = [
            'id', 'name', 'location', 'description', 
            'capacity', 'open_time', 'close_time', 'is_active',
            'available_seats', 'actual_seats', 'is_open_now',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']
    
    def get_available_seats(self, obj):
        """获取可用座位数量"""
        return obj.seats.filter(status='available').count()
    
    def get_actual_seats(self, obj):
        """获取实际座位总数"""
        return obj.seats.count()
    
    def get_is_open_now(self, obj):
        """判断自习室当前是否开放"""
        if hasattr(obj, 'is_open_now'):
            return obj.is_open_now()
        return True
    
    def validate_capacity(self, value):
        """验证容量字段 - 不能为负数"""
        if value < 0:
            raise serializers.ValidationError("容量不能为负数")
        return value


class UserSerializer(serializers.ModelSerializer):
    """用户模型基础序列化器"""
    
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name']


class UserProfileSerializer(serializers.ModelSerializer):
    """用户资料序列化器 """
    # 从关联的User模型读取字段
    email = serializers.EmailField(source='user.email', read_only=True)
    username = serializers.CharField(source='user.username', read_only=True)
    first_name = serializers.CharField(source='user.first_name', required=False)
    last_name = serializers.CharField(source='user.last_name', required=False)

    class Meta:
        model = UserProfile
        fields = [
            'id', 'role', 'dob', 'hobbies', 'contact_number', 'location',
            'latitude', 'longitude', 'StudyRoom', 'email', 'username',
            'first_name', 'last_name'
        ]

    def update(self, instance, validated_data):
        """更新时同时更新关联User模型的字段"""
        user_data = validated_data.pop('user', {})
        instance.user.email = user_data.get('email', instance.user.email)
        instance.user.first_name = user_data.get('first_name', instance.user.first_name)
        instance.user.last_name = user_data.get('last_name', instance.user.last_name)
        instance.user.save()
        return super().update(instance, validated_data)


class UserSignupSerializer(serializers.ModelSerializer):
    """用户注册序列化器"""
    role = serializers.ChoiceField(choices=['admin', 'student'], required=True)

    class Meta:
        model = User
        fields = ['username', 'email', 'password', 'role']

    def create(self, validated_data):
        """创建用户"""
        user = User(
            username=validated_data['username'],
            email=validated_data['email']
        )
        user.set_password(validated_data['password'])
        user.save()

        # 创建用户资料
        role = validated_data['role']
        user_profile = UserProfile.objects.create(user=user, role=role)

        # 生成并保存验证码
        verification_code = random.randint(100000, 999999)
        user_profile.verification_code = verification_code
        user_profile.save()

        # 发送验证邮件
        send_mail(
            'StudyRoom Seat Management: Verify Your Account',
            f'Your verification code is {verification_code}',
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
        )

        return user

class ApproveUserSerializer(serializers.ModelSerializer):
    """用户审批序列化器"""
    role = serializers.ChoiceField(choices=['admin', 'student'], required=True)

    class Meta:
        model = UserProfile
        fields = ['role']


class BookingSerializer(serializers.ModelSerializer):
    """预约记录序列化器"""
    studyroom_name = serializers.CharField(source='study_room.name', read_only=True)  
    seat_number = serializers.CharField(source='seat.seat_number', read_only=True)   
    seat_position = serializers.SerializerMethodField(read_only=True)                
    
    class Meta:
        model = Booking
        fields = [
            'id', 'user', 'seat', 'study_room', 'studyroom_name', 
            'seat_number', 'seat_position', 'booking_date', 'start_time',
            'end_time', 'status', 'check_in_time', 'check_out_time',
            'notes', 'created_at'
        ]
    
    def get_seat_position(self, obj):
        """获取座位的位置描述"""
        return f"第{obj.seat.row}排第{obj.seat.column}列"