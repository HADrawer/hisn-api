import os
if os.getenv('FIRASAH_DEMO') != '1' or os.getenv('DATABASE_URL') != 'sqlite:///./firasah-demo.db':
    raise SystemExit('Demo seed requires dedicated SQLite database and FIRASAH_DEMO=1')
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from main import engine, User, Child, Activity, hasher
with Session(engine) as s:
    user=s.scalar(select(User).where(User.email=='parent@firasah.test'))
    if not user:
        user=User(email='parent@firasah.test',password=hasher.hash('Demo@123456'));s.add(user);s.flush()
        for name,age in [('Amina',12),('Omar',9)]:
            child=Child(owner_id=user.id,name=name,age=age,screen_time=True,apps=False,websites=False,sessions=False);s.add(child);s.flush()
            for day in range(14):
                s.add(Activity(child_id=child.id,category='screen_time',minutes=50+(day*13)%90,occurred_at=datetime.now(timezone.utc)-timedelta(days=day),source='demo'))
        s.commit()
print('Local demo database ready.')
