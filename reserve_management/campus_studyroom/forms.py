from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from .models import UserProfile, StudyRoom

class UserRegistrationForm(UserCreationForm):
    """用户注册表单"""
    
    email = forms.EmailField(
        required=True,
        label='邮箱',
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': '请输入邮箱'})
    )
    
    student_id = forms.CharField(
        required=True,
        max_length=20,
        label='学号',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '请输入学号'})
    )
    
    school = forms.CharField(
        required=True,
        max_length=100,
        label='学校',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '请输入学校名称'})
    )
    
    class Meta:
        model = User
        fields = ['username', 'email', 'student_id', 'school', 'password1', 'password2']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '请输入用户名'}),
        }
        labels = {
            'username': '用户名',
            'password1': '密码',
            'password2': '确认密码',
        }
    
    def clean_email(self):
        """验证邮箱是否已被注册"""
        email = self.cleaned_data.get('email')
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError('该邮箱已被注册')
        return email

class UserLoginForm(AuthenticationForm):
    """用户登录表单"""
    
    username = forms.CharField(
        label='用户名',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '请输入用户名'})
    )
    password = forms.CharField(
        label='密码',
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': '请输入密码'})
    )
    
    error_messages = {
        'invalid_login': '用户名或密码错误',
        'inactive': '账户未激活',
    }


class UserProfileForm(forms.ModelForm):
    """用户资料表单"""  
    username = forms.CharField(
        label='用户名',
        widget=forms.TextInput(attrs={
            'class': 'form-control', 
            'readonly': 'readonly',  
            'placeholder': '用户名'
        }),
        required=False
    )
    
    email = forms.EmailField(
        label='登录邮箱',
        widget=forms.EmailInput(attrs={
            'class': 'form-control', 
            'placeholder': '请输入邮箱地址'
        }),
        required=True
    )
    
    birth_date = forms.DateField(
        label='出生日期',
        widget=forms.DateInput(
            attrs={
                'class': 'form-control', 
                'type': 'date', 
                'placeholder': '请选择出生日期'
            },
            format='%Y-%m-%d'
        ),
        required=False,
        input_formats=['%Y-%m-%d', '%Y/%m/%d', '%d/%m/%Y', '%m/%d/%Y', '%Y年%m月%d日']  # 支持多种日期格式
    )
    
    class Meta:
        model = UserProfile
        fields = [
            'real_name', 'gender', 'birth_date',
            'school', 'student_id', 'department', 'major', 
            'class_name', 'admission_year',
            'phone'
        ]
        widgets = {
            'real_name': forms.TextInput(attrs={
                'class': 'form-control', 
                'placeholder': '请输入真实姓名'
            }),
            'gender': forms.Select(attrs={
                'class': 'form-control'
            }),
            'school': forms.Select(attrs={  # 使用下拉选择，需要在视图中提供选项
                'class': 'form-control'
            }),
            'student_id': forms.TextInput(attrs={
                'class': 'form-control', 
                'placeholder': '请输入学号'
            }),
            'department': forms.TextInput(attrs={
                'class': 'form-control', 
                'placeholder': '请输入院系'
            }),
            'major': forms.TextInput(attrs={
                'class': 'form-control', 
                'placeholder': '请输入专业'
            }),
            'class_name': forms.TextInput(attrs={
                'class': 'form-control', 
                'placeholder': '请输入班级'
            }),
            'admission_year': forms.NumberInput(attrs={
                'class': 'form-control', 
                'min': 2000, 
                'max': 2030,
                'placeholder': '如：2022'
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-control', 
                'placeholder': '请输入手机号码'
            }),
        }
        labels = {
            'real_name': '真实姓名',
            'gender': '性别',
            'school': '学校',
            'student_id': '学号',
            'department': '院系',
            'major': '专业',
            'class_name': '班级',
            'admission_year': '入学年份',
            'phone': '手机号码',
        }
    
    def __init__(self, *args, **kwargs):
        """初始化表单"""
        super().__init__(*args, **kwargs)
        
        if self.instance and self.instance.user:
            self.fields['username'].initial = self.instance.user.username
            self.fields['email'].initial = self.instance.user.email
        
        # 格式化日期字段的初始值
        if self.instance and self.instance.birth_date:
            try:
                self.initial['birth_date'] = self.instance.birth_date.strftime('%Y-%m-%d')
            except (AttributeError, ValueError):
                pass
    
    def save(self, commit=True):
        """保存表单数据"""
        profile = super().save(commit=False)
        
        # 同步更新关联User模型的邮箱
        if self.instance and self.instance.user:
            user = self.instance.user
            if 'email' in self.cleaned_data:
                user.email = self.cleaned_data['email']
                user.save()
        
        if commit:
            profile.save()
        
        return profile
    
    def clean_admission_year(self):
        """验证入学年份范围"""
        year = self.cleaned_data.get('admission_year')
        if year and (year < 2000 or year > 2030):
            raise forms.ValidationError('请输入合理的入学年份（2000-2030）')
        return year
    
    def clean_student_id(self):
        """验证学号唯一性"""
        student_id = self.cleaned_data.get('student_id')
        if student_id:
            # 编辑时排除自己，检查其他用户是否使用该学号
            if self.instance and self.instance.pk:
                if UserProfile.objects.filter(student_id=student_id).exclude(pk=self.instance.pk).exists():
                    raise forms.ValidationError('该学号已被注册')
            else:
                if UserProfile.objects.filter(student_id=student_id).exists():
                    raise forms.ValidationError('该学号已被注册')
        return student_id

class StudyRoomForm(forms.ModelForm):
    """自习室表单""" 
    class Meta:
        model = StudyRoom
        fields = ['name', 'location', 'description', 'capacity', 'open_time', 'close_time']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'capacity': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 0,
                'help_text': '0表示不限制座位数'
            }),
            'open_time': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),  # HTML5时间选择器
            'close_time': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
        }
        labels = {
            'name': '自习室名称',
            'location': '地点',
            'description': '描述',
            'capacity': '座位容量',
            'open_time': '开放时间',
            'close_time': '关闭时间',
        }
        help_texts = {
            'capacity': '0表示不限制座位数，大于0表示最大座位数'
        }