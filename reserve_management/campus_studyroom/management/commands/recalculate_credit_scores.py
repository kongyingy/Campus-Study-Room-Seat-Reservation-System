# campus_studyroom/management/commands/recalculate_credit_scores.py
from django.core.management.base import BaseCommand
from django.db import transaction
from campus_studyroom.models import CreditLog, UserProfile


class Command(BaseCommand):
    help = '重新计算所有用户的信用分（基于积分记录）'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='只查看，不实际修改')
        parser.add_argument('--user', type=str, help='只重新计算指定用户的信用分')

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        target_username = options.get('user')
        
        self.stdout.write(self.style.SUCCESS('=' * 70))
        self.stdout.write('重新计算用户信用分')
        if dry_run:
            self.stdout.write('（仅查看模式，不会实际修改数据）')
        if target_username:
            self.stdout.write(f'（只计算用户: {target_username}）')
        self.stdout.write('=' * 70)
        
        # 获取要处理的用户
        if target_username:
            users = UserProfile.objects.filter(user__username=target_username)
            if not users.exists():
                self.stdout.write(self.style.ERROR(f'用户 {target_username} 不存在'))
                return
        else:
            users = UserProfile.objects.all()
        
        stats = {
            'total': 0,
            'updated': 0,
            'error': 0,
        }
        
        for profile in users:
            stats['total'] += 1
            username = profile.user.username
            
            # 获取该用户的所有积分记录（按时间顺序）
            logs = CreditLog.objects.filter(user=profile.user).order_by('created_at')
            
            if not logs.exists():
                self.stdout.write(f'  ⏭️ {username}: 无积分记录')
                continue
            
            # 重新计算信用分（从100分开始）
            new_score = 100
            log_details = []
            
            for log in logs:
                old_score = new_score
                new_score += log.points_change
                log_details.append({
                    'created_at': log.created_at,
                    'points_change': log.points_change,
                    'reason': log.reason,
                    'old_score': old_score,
                    'new_score': new_score
                })
            
            old_credit_score = profile.credit_score
            
            if new_score != old_credit_score:
                stats['updated'] += 1
                
                self.stdout.write(f'  📊 {username}: 原信用分 {old_credit_score} → 计算信用分 {new_score} (差异 {new_score - old_credit_score})')
                
                if not dry_run:
                    with transaction.atomic():
                        # 更新用户信用分
                        profile.credit_score = new_score
                        profile.save()
                        
                        # 更新每条积分记录的 old_score 和 new_score
                        for i, log in enumerate(logs):
                            detail = log_details[i]
                            log.old_score = detail['old_score']
                            log.new_score = detail['new_score']
                            log.save()
                        
                        self.stdout.write(f'    ✓ 已更新 {username} 的信用分和 {len(logs)} 条积分记录')
            else:
                self.stdout.write(f'  ✓ {username}: 信用分正确 ({new_score}分)')
        
        # 输出统计结果
        self.stdout.write(self.style.SUCCESS('\n' + '=' * 70))
        self.stdout.write(f'统计结果:')
        self.stdout.write(f'  - 处理用户数: {stats["total"]}')
        self.stdout.write(f'  - 需要更新: {stats["updated"]}')
        
        if dry_run:
            self.stdout.write(self.style.WARNING('\n提示: 使用 --update 参数执行实际更新'))
        else:
            self.stdout.write(self.style.SUCCESS(f'\n✅ 成功更新 {stats["updated"]} 个用户的信用分'))
        
        self.stdout.write(self.style.SUCCESS('=' * 70))