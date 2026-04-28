from django.db import migrations

def update_remaining_permissions(apps, schema_editor):
    """更新剩余的权限名称"""
    Permission = apps.get_model('auth', 'Permission')
    
    # 剩余需要更新的权限映射
    remaining_map = {
        # 认证和授权相关的英文提示
        'Choose 权限 by selecting them and then select the "Choose" arrow button.': '通过选择权限然后点击"选择"箭头按钮来选择权限',
        'Remove 权限 by selecting them and then select the "Remove" arrow button.': '通过选择权限然后点击"移除"箭头按钮来移除权限',
        
        # 如果有其他需要翻译的文本，可以在这里添加
        'Available permissions': '可用权限',
        'Chosen permissions': '已选权限',
        'Filter': '过滤',
        'Choose all': '选择全部',
        'Remove all': '移除全部',
    }
    
    # 注意：这些是界面文本，不是数据库中的权限名称
    # 如果需要翻译界面文本，可能需要修改 Django 的翻译文件
    
    # 更新权限名称（数据库中存储的权限）
    campus_permissions = {
        # 预约记录权限（确保这些被正确更新）
        'Can add 预约记录': '可以添加预约记录',
        'Can change 预约记录': '可以修改预约记录',
        'Can delete 预约记录': '可以删除预约记录',
        'Can view 预约记录': '可以查看预约记录',
        
        # 签到记录权限
        'Can add 签到记录': '可以添加签到记录',
        'Can change 签到记录': '可以修改签到记录',
        'Can delete 签到记录': '可以删除签到记录',
        'Can view 签到记录': '可以查看签到记录',
        
        # 座位权限
        'Can add 座位': '可以添加座位',
        'Can change 座位': '可以修改座位',
        'Can delete 座位': '可以删除座位',
        'Can view 座位': '可以查看座位',
        
        # 自习室权限
        'Can add 自习室': '可以添加自习室',
        'Can change 自习室': '可以修改自习室',
        'Can delete 自习室': '可以删除自习室',
        'Can view 自习室': '可以查看自习室',
        
        # 用户资料权限
        'Can add 用户资料': '可以添加用户资料',
        'Can change 用户资料': '可以修改用户资料',
        'Can delete 用户资料': '可以删除用户资料',
        'Can view 用户资料': '可以查看用户资料',
        
        # 违规举报权限
        'Can add 违规举报': '可以添加违规举报',
        'Can change 违规举报': '可以修改违规举报',
        'Can delete 违规举报': '可以删除违规举报',
        'Can view 违规举报': '可以查看违规举报',
        
        # 志愿者申请权限
        'Can add 志愿者申请': '可以添加志愿者申请',
        'Can change 志愿者申请': '可以修改志愿者申请',
        'Can delete 志愿者申请': '可以删除志愿者申请',
        'Can view 志愿者申请': '可以查看志愿者申请',
    }
    
    # 更新权限
    for old_name, new_name in campus_permissions.items():
        try:
            # 查找包含这个名称的权限
            perms = Permission.objects.filter(name__contains=old_name)
            for perm in perms:
                perm.name = new_name
                perm.save()
                print(f'已更新权限: {old_name} -> {new_name}')
        except Exception as e:
            print(f'更新权限 {old_name} 时出错: {e}')

class Migration(migrations.Migration):
    dependencies = [
        ('campus_studyroom', '0012_chinese_permissions'), 
    ]

    operations = [
        migrations.RunPython(update_remaining_permissions),
    ]