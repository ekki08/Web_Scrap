from scheduler import Scheduler

scheduler = Scheduler()

# Add some URLs
scheduler.add_url("https://a")
scheduler.add_url("https://a")
scheduler.add_url("https://a")

print("Queue size:", scheduler.size())

# Process URLs
while scheduler.has_pending():
    url = scheduler.get_next_url()
    print("Scraping:", url)
