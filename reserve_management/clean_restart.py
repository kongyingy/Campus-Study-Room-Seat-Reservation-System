import os
import sys
import shutil
import django
from django.conf import settings

# 设置 Django 环境
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'reserve_management.settings')
django.setup()

print("=" * 50)
print("开始彻底清理 Django 缓存和模板缓存")

# 1. 清理所有 .pyc 文件和 __pycache__ 目录
for root, dirs, files in os.walk('.'):
    for file in files:
        if file.endswith('.pyc'):
            os.remove(os.path.join(root, file))
    for dir_name in dirs:
        if dir_name == '__pycache__':
            shutil.rmtree(os.path.join(root, dir_name), ignore_errors=True)

# 2. 重置模板加载器
from django.template import engines
for engine in engines.all():
    if hasattr(engine.engine, 'template_loaders'):
        for loader in engine.engine.template_loaders:
            if hasattr(loader, 'reset'):
                loader.reset()

# 3. 清空 Django 缓存
from django.core.cache import cache
cache.clear()

# 4. 清除已导入的模块（强制重新加载）
modules_to_delete = []
for module_name in list(sys.modules.keys()):
    if module_name.startswith('campus_studyroom') or 'admin' in module_name:
        modules_to_delete.append(module_name)

for module_name in modules_to_delete:
    del sys.modules[module_name]

print("✅ 清理完成！")
print("=" * 50)
print("\n现在请手动运行：python manage.py runserver")