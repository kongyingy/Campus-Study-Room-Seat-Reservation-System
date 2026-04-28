from django.core.management.base import BaseCommand
from campus_studyroom.models import UserProfile

class Command(BaseCommand):
    help = '设置所有志愿者的预约天数为14天'

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=14,
            help='设置预约天数，默认为14天'
        )

    def handle(self, *args, **options):
        days = options['days']
        
        # 更新所有志愿者
        volunteers = UserProfile.objects.filter(role='volunteer')
        count = volunteers.count()
        
        if count == 0:
            self.stdout.write(self.style.WARNING('没有找到志愿者用户'))
            return
        
        volunteers.update(advance_booking_days=days)
        
        self.stdout.write(
            self.style.SUCCESS(f'成功将 {count} 个志愿者的预约天数设置为 {days} 天')
        )
        
        # 显示更新后的列表
        self.stdout.write('\n更新后的志愿者列表：')
        for v in volunteers:
            self.stdout.write(f'  - {v.user.username}: {v.advance_booking_days}天')