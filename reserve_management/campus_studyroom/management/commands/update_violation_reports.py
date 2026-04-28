# campus_studyroom/management/commands/update_violation_reports.py
from django.core.management.base import BaseCommand
from django.db import transaction
from campus_studyroom.models import ViolationReport


class Command(BaseCommand):
    help = '更新历史举报记录的扣分，统一为新规则'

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
        self.stdout.write('更新历史举报记录的扣分')
        if dry_run:
            self.stdout.write('（仅查看模式，不会实际修改数据）')
        else:
            self.stdout.write('（更新模式，将修改历史举报记录）')
        self.stdout.write('=' * 70)
        
        # 定义旧扣分到新扣分的映射
        old_to_new_points = {
            20: 10,   # 预约未到: 20 → 10
            10: 5,    # 迟到: 10 → 5
            5: 3,     # 早退/暂离超时: 5 → 3
            50: 20,   # 损坏公物: 50 → 20
        }
        
        stats = {
            'total': 0,
            'updated': 0,
            'skipped': 0,
        }
        
        # 获取所有已核实的举报
        reports = ViolationReport.objects.filter(status='verified')
        
        for report in reports:
            stats['total'] += 1
            old_points = report.points_deducted
            violation_type = report.violation_type
            
            # 根据违规类型确定新扣分
            new_points_map = {
                'no_show': 10,
                'late_checkin': 5,
                'early_checkout': 3,
                'temp_leave_timeout': 3,
                'checkout_timeout': 3,
                'damage': 20,
                'other': 5,
            }
            new_points = new_points_map.get(violation_type, 5)
            
            # 如果旧扣分与规则不符，则更新
            if old_points != new_points:
                stats['updated'] += 1
                self.stdout.write(f'  📝 举报 ID {report.id}: {report.offender.username} - {report.get_violation_type_display()}')
                self.stdout.write(f'      扣分: {old_points} → {new_points}')
                
                if not dry_run:
                    with transaction.atomic():
                        report.points_deducted = new_points
                        report.save()
                        self.stdout.write(f'      ✓ 已更新')
            else:
                stats['skipped'] += 1
                self.stdout.write(f'  ✓ 举报 ID {report.id}: 扣分正确 ({old_points}分)')
        
        # 输出统计结果
        self.stdout.write(self.style.SUCCESS('\n' + '=' * 70))
        self.stdout.write(f'统计结果:')
        self.stdout.write(f'  - 总记录数: {stats["total"]}')
        self.stdout.write(f'  - 需要更新: {stats["updated"]}')
        self.stdout.write(f'  - 无需更新: {stats["skipped"]}')
        
        if dry_run:
            self.stdout.write(self.style.WARNING('\n提示: 使用 --update 参数执行实际更新'))
        else:
            self.stdout.write(self.style.SUCCESS(f'\n✅ 成功更新 {stats["updated"]} 条举报记录'))
        
        self.stdout.write(self.style.SUCCESS('=' * 70))