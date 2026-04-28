from django.core.management.base import BaseCommand
from django.db import transaction
from campus_studyroom.models import CreditLog, UserProfile


class Command(BaseCommand):
    help = '更新历史积分记录，统一为新规则'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='只查看，不实际修改')
        parser.add_argument('--update', action='store_true', help='实际修改数据')

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        do_update = options['update']
        
        if not dry_run and not do_update:
            self.stdout.write(self.style.WARNING('请使用 --dry-run 查看，或 --update 实际修改'))
            return
        
        self.stdout.write(self.style.SUCCESS('=' * 70))
        self.stdout.write('历史积分记录更新脚本')
        if dry_run:
            self.stdout.write('（仅查看模式，不会实际修改数据）')
        else:
            self.stdout.write('（更新模式，将修改历史积分记录）')
        self.stdout.write('=' * 70)
        
        # 定义旧规则到新规则的映射
        rule_mapping = {
            # 扣分项
            '预约未到': {'old': -20, 'new': -10},
            '预约未到 -': {'old': -20, 'new': -10},
            '未签到': {'old': -20, 'new': -10},
            '迟到 - 迟到': {'old': -10, 'new': -5},
            '轻微迟到': {'old': -1, 'new': -2},
            '严重迟到': {'old': -5, 'new': -5},
            '早退 - 早退': {'old': -5, 'new': -3},
            '轻微早退': {'old': -1, 'new': -2},
            '严重早退': {'old': -5, 'new': -5},
            '暂离超时': {'old': -5, 'new': -3},
            '超时未签退': {'old': -5, 'new': -3},
            '损坏公物': {'old': -50, 'new': -20},
            '其他违规': {'old': -5, 'new': -5},
            
            # 加分项
            '成功举报': {'old': 10, 'new': 5},
            '成功签到': {'old': 5, 'new': 5},
            '成功签退': {'old': 3, 'new': 3},
            '连续使用': {'old': 1, 'new': 1},
            '志愿服务': {'old': 15, 'new': 15},
        }
        
        stats = {
            'total': 0,
            'updated': 0,
            'skipped': 0,
            'error': 0,
        }
        
        # 获取所有积分记录
        all_logs = CreditLog.objects.all().order_by('created_at')
        
        for log in all_logs:
            stats['total'] += 1
            old_points = log.points_change
            reason = log.reason
            new_points = None
            matched_keyword = None
            
            # 检查匹配规则
            for keyword, mapping in rule_mapping.items():
                if keyword in reason:
                    if mapping['old'] == old_points:
                        new_points = mapping['new']
                        matched_keyword = keyword
                        break
            
            if new_points is not None and new_points != old_points:
                stats['updated'] += 1
                points_diff = new_points - old_points
                
                if not dry_run:
                    with transaction.atomic():
                        # 更新积分记录
                        log.points_change = new_points
                        log.new_score = log.new_score + points_diff
                        log.reason = f'{reason} [已更新：{old_points}→{new_points}]'
                        log.save()
                        
                        # 更新对应用户的信用分
                        user_profile = log.user.userprofile
                        user_profile.credit_score += points_diff
                        user_profile.save()
                        
                        self.stdout.write(
                            f'  ✓ 更新: {log.user.username} - {matched_keyword} '
                            f'({old_points} → {new_points})'
                        )
                else:
                    self.stdout.write(
                        f'  📝 将更新: {log.user.username} - {matched_keyword} '
                        f'({old_points} → {new_points})'
                    )
            else:
                stats['skipped'] += 1
                if new_points is None:
                    if not dry_run:
                        self.stdout.write(f'  ⏭️ 跳过: {log.user.username} - {reason[:40]}... (未匹配规则)')
        
        # 输出统计结果
        self.stdout.write(self.style.SUCCESS('\n' + '=' * 70))
        self.stdout.write(f'统计结果:')
        self.stdout.write(f'  - 总记录数: {stats["total"]}')
        self.stdout.write(f'  - 需要更新: {stats["updated"]}')
        self.stdout.write(f'  - 无需更新: {stats["skipped"]}')
        
        if dry_run:
            self.stdout.write(self.style.WARNING('\n提示: 使用 --update 参数执行实际更新'))
        else:
            self.stdout.write(self.style.SUCCESS(f'\n✅ 成功更新 {stats["updated"]} 条积分记录'))
        
        self.stdout.write(self.style.SUCCESS('=' * 70))