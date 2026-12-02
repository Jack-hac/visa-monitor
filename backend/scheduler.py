
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime

scheduler = BackgroundScheduler()


def simulated_availability_check():

    print("\n===================================")
    print("AUTOMATIC AVAILABILITY CHECK STARTED")
    print("Time:", datetime.now())
    print("===================================")

    # Temporary simulated availability
    print("Checking simulated appointment availability...")

    print("Simulation check completed successfully.")


def start_scheduler():

    if not scheduler.running:

        scheduler.add_job(
            simulated_availability_check,
            trigger="interval",
            minutes=1,
            id="visa_availability_check",
            replace_existing=True
        )

        scheduler.start()

        print("Availability scheduler started successfully.")


def stop_scheduler():

    if scheduler.running:

        scheduler.shutdown(wait=False)

        print("Availability scheduler stopped.")
