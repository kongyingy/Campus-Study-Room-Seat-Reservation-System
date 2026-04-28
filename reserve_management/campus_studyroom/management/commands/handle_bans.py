# campus_studyroom/management/commands/handle_bans.py

from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from django.db import transaction


class Command(BaseCommand):
    help = '处理用户封禁和解禁（信用分低于10分封禁7天或30天，到期解禁并恢复20分）'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='只检查，不实际执行')
        parser.add_argument('--verbose', action='store_true', help='显示详细信息')

    def handle(self, *args, **options):
        from campus_studyroom.models import UserProfile, CreditLog
        
        dry_run = options['dry_run']
        verbose = options['verbose']
        
        now = timezone.localtime(timezone.now())
        today = now.date()
        
        self.stdout.write(self.style.SUCCESS('=' * 70))
        self.stdout.write(f'[{now.strftime("%Y-%m-%d %H:%M:%S")}] 处理用户封禁/解禁...')
        if dry_run:
            self.stdout.write('（仅检查模式，不会实际修改数据）')
        self.stdout.write('=' * 70)
        
        stats = {'unbans': 0, 'currently_banned': 0}
        
        # ========== 1. 处理需要解禁的用户（封禁截止日期已到）==========
        users_to_unban = UserProfile.objects.filter(
            ban_until__isnull=False,
            ban_until__lte=today
        )
        
        for profile in users_to_unban:
            stats['unbans'] += 1
            old_score = profile.credit_score
            
            if verbose:
                self.stdout.write(self.style.SUCCESS(
                    f'  ✅ 【解禁】用户 {profile.user.username} | '
                    f'原信用分: {old_score}分 → 恢复为20分 | '
                    f'累计封禁次数: {profile.ban_count}'
                ))
            
            if not dry_run:
                with transaction.atomic():
                    profile.credit_score = 20
                    profile.ban_until = None
                    profile.ban_reason = ''
                    profile.save()
                    
                    CreditLog.objects.create(
                        user=profile.user,
                        points_change=20 - old_score,
                        reason=f'封禁到期解禁，恢复信用分至20分（累计封禁{profile.ban_count}次）',
                        old_score=old_score,
                        new_score=20,
                        booking=None
                    )
        
        self.stdout.write(f'✓ 解禁用户: {stats["unbans"]} 条')
        
        # ========== 2. 显示当前被封禁的用户 ==========
        currently_banned = UserProfile.objects.filter(
            ban_until__isnull=False,
            ban_until__gt=today
        )
        
        if currently_banned.exists():
            stats['currently_banned'] = currently_banned.count()
            self.stdout.write(self.style.WARNING(f'\n⚠️ 当前被封禁的用户 ({stats["currently_banned"]}人):'))
            for profile in currently_banned:
                days_left = (profile.ban_until - today).days
                self.stdout.write(
                    f'  - {profile.user.username}: 信用分{profile.credit_score}分, '
                    f'剩余{days_left}天解禁 ({profile.ban_until}) | '
                    f'累计封禁次数: {profile.ban_count}'
                )
        
        # ========== 3. 输出汇总 ==========
        self.stdout.write(self.style.SUCCESS('\n' + '=' * 70))
        self.stdout.write(f'处理完成！')
        self.stdout.write(f'  - 解禁用户: {stats["unbans"]} 条')
        self.stdout.write(f'  - 当前封禁中: {stats["currently_banned"]} 人')
        self.stdout.write(self.style.SUCCESS('=' * 70))