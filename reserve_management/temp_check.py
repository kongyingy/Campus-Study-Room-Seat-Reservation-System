from campus_studyroom.models import Booking 
from django.utils import timezone 
 
now = timezone.now() 
today = now.date() 
current_time = now.time() 
 
print(f'当前时间: {now.strftime("m-H:S")}') 
print(f'今天日期: {today}') 
print(f'当前时间: {current_time}') 
print('=' * 60) 
 
print('\n【所有未签到的预约】') 
bookings = Booking.objects.filter( 
    status='reserved', 
    check_in_time__isnull=True 
).order_by('booking_date', 'start_time') 
 
for b in bookings: 
