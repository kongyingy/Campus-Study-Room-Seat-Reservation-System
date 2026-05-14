from django.apps import AppConfig
import os


class CampusStudyroomConfig(AppConfig):
    """校园自习室应用配置类"""
    default_auto_field = 'django.db.models.BigAutoField'  
    name = 'campus_studyroom'  
    verbose_name = '校园自习室管理'  # 后台管理界面显示的名称

    def ready(self):
        """
        应用启动时执行的方法
        """
        import sys
        
        # 排除管理命令：跳过数据库迁移相关命令
        if 'migrate' in sys.argv or 'makemigrations' in sys.argv:
            return
        
        # 排除Django Shell
        if 'shell' in sys.argv:
            return
        
        # 排除单元测试
        if 'test' in sys.argv:
            return
        
        try:
            # 尝试导入并启动调度器
            from .scheduler import start_scheduler
            start_scheduler()
        except ImportError:
            print("⚠️ APScheduler 未安装，定时任务未启动")
        except Exception as e:
            # 其他异常的处理
            print(f"❌ 启动调度器失败: {e}")