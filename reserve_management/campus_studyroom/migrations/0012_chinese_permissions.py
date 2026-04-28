from django.db import migrations

def update_permission_names(apps, schema_editor):
    """直接更新权限名称"""
    Permission = apps.get_model('auth', 'Permission')
    
    # 权限名称映射表
    permission_map = {
        # 日志记录相关
        'Can add log entry': '可以添加日志记录',
        'Can change log entry': '可以修改日志记录',
        'Can delete log entry': '可以删除日志记录',
        'Can view log entry': '可以查看日志记录',
        
        # 组相关
        'Can add group': '可以添加组',
        'Can change group': '可以修改组',
        'Can delete group': '可以删除组',
        'Can view group': '可以查看组',
        
        # 权限相关
        'Can add permission': '可以添加权限',
        'Can change permission': '可以修改权限',
        'Can delete permission': '可以删除权限',
        'Can view permission': '可以查看权限',
        
        # 用户相关
        'Can add user': '可以添加用户',
        'Can change user': '可以修改用户',
        'Can delete user': '可以删除用户',
        'Can view user': '可以查看用户',
        
        # 内容类型相关
        'Can add content type': '可以添加内容类型',
        'Can change content type': '可以修改内容类型',
        'Can delete content type': '可以删除内容类型',
        'Can view content type': '可以查看内容类型',
        
        # session 相关
        'Can add session': '可以添加会话',
        'Can change session': '可以修改会话',
        'Can delete session': '可以删除会话',
        'Can view session': '可以查看会话',
    }
    
    # 更新权限名称
    for permission in Permission.objects.all():
        if permission.name in permission_map:
            permission.name = permission_map[permission.name]
            permission.save()

class Migration(migrations.Migration):
    dependencies = [
        ('campus_studyroom', '0011_alter_booking_options_alter_checkinrecord_options_and_more'),  # 请替换为您的最后一次迁移名称
    ]

    operations = [
        migrations.RunPython(update_permission_names),
    ]