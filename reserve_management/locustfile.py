# locustfile.py - 最终正确版
from locust import HttpUser, task, between
import random
from datetime import datetime
import re

class StudyRoomUser(HttpUser):
    wait_time = between(1, 3)
    
    def on_start(self):
        """用户登录 - 带 CSRF token 处理"""
        self.username = "test1"
        self.password = "test123"
        
        # 第1步：先 GET 登录页面，获取 CSRF token
        login_page_response = self.client.get("/login/")
        
        # 第2步：从 cookie 中获取 CSRF token
        csrf_token = None
        if "csrftoken" in self.client.cookies:
            csrf_token = self.client.cookies["csrftoken"]
            print(f"✅ 获取到 CSRF token: {csrf_token[:20]}...")
        
        # 第3步：发送登录请求
        login_data = {
            "username": self.username,
            "password": self.password,
        }
        
        headers = {}
        if csrf_token:
            login_data["csrfmiddlewaretoken"] = csrf_token
            headers["X-CSRFToken"] = csrf_token
            headers["Referer"] = "http://127.0.0.1:8000/login/"
        
        login_response = self.client.post("/login/", data=login_data, headers=headers)
        
        if login_response.status_code == 200:
            print(f"✅ {self.username} 登录成功")
        else:
            print(f"❌ 登录失败: {login_response.status_code}")
    
    @task(3)
    def view_studyrooms(self):
        """查看自习室列表"""
        self.client.get("/studyrooms/")
    
    @task(2)
    def view_seat_map(self):
        """查看座位图"""
        studyroom_id = random.randint(1, 3)
        self.client.get(f"/studyroom/{studyroom_id}/select-seat/")
    
    @task(1)
    def make_booking(self):
        """预约座位 - 使用正确的路径 /book/ 而不是 /booking/"""
        today = datetime.now().date()
        start_hour = random.randint(9, 18)
        start_minute = random.choice([0, 30])  # 整点或半点
        seat_number = random.randint(1, 80)
        
        # 准备 CSRF token
        headers = {}
        if "csrftoken" in self.client.cookies:
            headers["X-CSRFToken"] = self.client.cookies["csrftoken"]
            headers["Referer"] = f"http://127.0.0.1:8000/studyroom/1/select-seat/"
        
        # 关键修正：使用 /book/ 而不是 /booking/
        response = self.client.post(
            f"/seat/{seat_number}/book/",  # ← 这里是 book，不是 booking
            params={
                "date": today.strftime("%Y-%m-%d"),
                "start": f"{start_hour:02d}:{start_minute:02d}",
                "end": f"{start_hour+2:02d}:{start_minute:02d}"
            },
            headers=headers,
            allow_redirects=False  # 不自动跟随重定向，以便捕获 302
        )
        
        # 302 表示预约成功（重定向到 dashboard）
        if response.status_code == 302:
            print(f"✅ 预约座位 {seat_number} 成功")
        elif response.status_code == 409:
            print(f"⚠️ 座位 {seat_number} 已被预约（正常业务逻辑）")
        else:
            print(f"❌ 预约失败: {response.status_code}")