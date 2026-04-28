from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from campus_studyroom.models import UserProfile


class Command(BaseCommand):
    help = '解除信用分已恢复的用户的封禁状态'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='只查看，不实际修改')
        parser.add_argument('--user', type=str, help='只解除指定用户的封禁')
        parser.add_argument('--all', action='store_true', help='解除所有封禁用户（无论信用分）')

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        target_username = options.get('user')
        unban_all = options.get('all')
        
        self.stdout.write(self.style.SUCCESS('=' * 70))
        self.stdout.write('解除用户封禁状态')
        if dry_run:
            self.stdout.write('（仅查看模式，不会实际修改数据）')
        if target_username:
            self.stdout.write(f'（只处理用户: {target_username}）')
        if unban_all:
            self.stdout.write('（解除所有封禁用户）')
        self.stdout.write('=' * 70)
        
        # 获取要处理的用户
        if target_username:
            users = UserProfile.objects.filter(user__username=target_username)
            if not users.exists():
                self.stdout.write(self.style.ERROR(f'用户 {target_username} 不存在'))
                return
        elif unban_all:
            # 解除所有封禁用户
            users = UserProfile.objects.filter(
                ban_until__isnull=False,
                ban_until__gt=timezone.now().date()
            )
        else:
            # 只处理信用分已恢复但仍在封禁中的用户
            users = UserProfile.objects.filter(
                ban_until__isnull=False,
                ban_until__gt=timezone.now().date(),
                credit_score__gte=10
            )
        
        stats = {
            'total': 0,
            'unbanned': 0,
            'skipped': 0,
            'error': 0,
        }
        
        for profile in users:
            stats['total'] += 1
            username = profile.user.username
            credit_score = profile.credit_score
            ban_until = profile.ban_until
            
            # 检查是否需要解除封禁
            should_unban = False
            reason = ""
            
            if unban_all:
                should_unban = True
                reason = "手动解除所有封禁"
            elif credit_score >= 10:
                should_unban = True
                reason = f"信用分已恢复至 {credit_score} 分（≥10分）"
            elif ban_until and ban_until <= timezone.now().date():
                should_unban = True
                reason = f"封禁时间已到期 ({ban_until})"
            
            if should_unban:
                stats['unbanned'] += 1
                self.stdout.write(f'  🔓 解除封禁: {username}')
                self.stdout.write(f'      信用分: {credit_score} 分')
                self.stdout.write(f'      原封禁至: {ban_until}')
                self.stdout.write(f'      原因: {reason}')
                
                if not dry_run:
                    profile.ban_until = None
                    profile.save()
                    self.stdout.write(f'      ✓ 已解除封禁')
            else:
                stats['skipped'] += 1
                self.stdout.write(f'  🔒 保持封禁: {username}')
                self.stdout.write(f'      信用分: {credit_score} 分')
                self.stdout.write(f'      封禁至: {ban_until}')
                self.stdout.write(f'      原因: 信用分未恢复 (需要≥10分)')
        
        # 输出统计结果
        self.stdout.write(self.style.SUCCESS('\n' + '=' * 70))
        self.stdout.write(f'统计结果:')
        self.stdout.write(f'  - 检查用户数: {stats["total"]}')
        self.stdout.write(f'  - 解除封禁: {stats["unbanned"]}')
        self.stdout.write(f'  - 保持封禁: {stats["skipped"]}')
        
        if dry_run:
            self.stdout.write(self.style.WARNING('\n提示: 使用 --update 参数执行实际修改'))
        else:
            self.stdout.write(self.style.SUCCESS(f'\n✅ 成功解除 {stats["unbanned"]} 个用户的封禁'))
        
        self.stdout.write(self.style.SUCCESS('=' * 70))