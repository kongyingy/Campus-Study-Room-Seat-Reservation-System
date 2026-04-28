from apscheduler.schedulers.background import BackgroundScheduler
from django.core.management import call_command
import logging
import os
from datetime import datetime

logger = logging.getLogger(__name__)

def process_timeout_job():
    """定时处理超时预约"""
    try:
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        print(f"\n{'='*50}")
        print(f"[{now}] 超时预约处理开始...")
        
        call_command('process_timeout')
        
        print(f"[{now}] 超时预约处理完成")
        print(f"{'='*50}\n")
        
    except Exception as e:
        print(f"[{now}] 超时预约处理失败: {e}")

def process_bans_job():
    """定时处理用户封禁/解禁"""
    try:
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        print(f"\n{'='*50}")
        print(f"[{now}] 封禁/解禁处理开始...")
        
        call_command('handle_bans', '--verbose')
        
        print(f"[{now}] 封禁/解禁处理完成")
        print(f"{'='*50}\n")
        
    except Exception as e:
        print(f"[{now}] 封禁/解禁处理失败: {e}")

def process_credit_restore_job():
    """每日恢复信用分（可选）"""
    try:
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        print(f"\n{'='*50}")
        print(f"[{now}] 信用分恢复任务开始...")
        
        call_command('restore_credit')
        
        print(f"[{now}] 信用分恢复任务完成")
        print(f"{'='*50}\n")
        
    except Exception as e:
        print(f"[{now}] 信用分恢复任务失败: {e}")

scheduler = BackgroundScheduler()

scheduler.add_job(
    process_timeout_job,
    'interval',
    minutes=5,
    id='process_timeout',
    replace_existing=True,
    next_run_time=datetime.now()  
)
print("✅ 定时任务已添加: process_timeout (每5分钟)")

scheduler.add_job(
    process_bans_job,
    'interval',
    minutes=5,
    id='process_bans',
    replace_existing=True,
    next_run_time=datetime.now()  
)
print("✅ 定时任务已添加: handle_bans (每5分钟)")



def start_scheduler():
    """启动调度器"""
    if os.environ.get('RUN_MAIN') or not os.environ.get('DJANGO_AUTORELOAD'):
        if not scheduler.running:
            scheduler.start()
            print("\n🕐 定时任务调度器已启动")
            print("   - 超时预约处理: 每5分钟执行一次")
            print("   - 封禁/解禁处理: 每5分钟执行一次")
            print("   - 立即执行一次\n")

def stop_scheduler():
    """停止调度器"""
    if scheduler.running:
        scheduler.shutdown()
        print("🕐 定时任务调度器已停止")