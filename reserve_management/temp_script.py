from campus_studyroom.models import Booking 
from django.utils import timezone 
 
now = timezone.now() 
today = now.date() 
current_time = now.time() 
 
print('📋 当前未签到的预约：') 
print('-' * 50) 
 
bookings = Booking.objects.filter( 
    status='reserved', 
    check_in_time__isnull=True 
).order_by('booking_date', 'start_time') 
 
if bookings: 
    for b in bookings: 
