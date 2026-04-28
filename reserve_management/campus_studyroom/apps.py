from django.apps import AppConfig
import os


class CampusStudyroomConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'campus_studyroom'
    verbose_name = '校园自习室管理'

    def ready(self):
        """应用启动时启动定时任务调度器"""
        import sys
        if 'migrate' in sys.argv or 'makemigrations' in sys.argv:
            return
        if 'shell' in sys.argv:
            return
        if 'test' in sys.argv:
            return
        
        try:
            from .scheduler import start_scheduler
            start_scheduler()
        except ImportError:
            print("⚠️ APScheduler 未安装，定时任务未启动")
        except Exception as e:
            print(f"❌ 启动调度器失败: {e}")