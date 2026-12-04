
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime
from threading import Lock
from dashboard_service import record_activity

from availability import AvailabilityInput, process_availability


# ==========================================
# SCHEDULER AND MONITORING STATUS
# ==========================================

scheduler = BackgroundScheduler()

monitoring_status = {
    "state": "stopped",
    "last_check_time": None,
    "last_successful_check_time": None,
    "last_check_result": None,
    "last_error": None,
    "connection_expired_at": None,
    "state_before_expiry": "stopped"
}

check_lock = Lock()
def log_monitoring_activity(event_type, description):
    try:
        record_activity(
            event_type=event_type,
            description=description
        )
    except Exception as error:
        print("Dashboard activity recording failed:", error)

# ==========================================
# INITIALIZE SCHEDULER
# ==========================================

def initialize_scheduler():

    if not scheduler.running:
        scheduler.start()
        print("Monitoring scheduler initialized.")


# ==========================================
# SIMULATED AVAILABILITY CHECK
# ==========================================

def simulated_availability_check():

    if monitoring_status["state"] != "running":
        return

    if not check_lock.acquire(blocking=False):
        print("Previous availability check is still running.")
        return

    try:

        print("\n===================================")
        print("AUTOMATIC AVAILABILITY CHECK STARTED")
        print("Time:", datetime.now())
        print("===================================")

        monitoring_status["last_check_time"] = (
            datetime.now().isoformat()
        )

        monitoring_status["last_error"] = None

        # Temporary simulated availability
        test_data = AvailabilityInput(
            destination_country="Spain",
            visa_type="Tourist",
            appointment_city="Islamabad",
            is_available=False
        )

        print("Checking simulated appointment availability...")

        result = process_availability(test_data)

        monitoring_status["last_successful_check_time"] = (
            datetime.now().isoformat()
        )

        monitoring_status["last_check_result"] = result

        print("Availability check completed successfully.")
        print("Result:", result)

    except Exception as error:

        monitoring_status["last_error"] = str(error)

        print("Availability check failed:", error)

    finally:

        check_lock.release()


# ==========================================
# CREATE MONITORING JOB
# ==========================================

def create_monitoring_job():

    if scheduler.get_job("visa_availability_check") is None:

        scheduler.add_job(
            simulated_availability_check,
            trigger="interval",
            minutes=1,
            id="visa_availability_check",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )


# ==========================================
# START MONITORING
# ==========================================

def start_scheduler():

    if monitoring_status["state"] == "connection_expired":

        return {
            "message": "Connection expired. Restore the connection first.",
            "state": "connection_expired"
        }

    initialize_scheduler()

    create_monitoring_job()

    job = scheduler.get_job("visa_availability_check")

    if job.next_run_time is None:
        scheduler.resume_job("visa_availability_check")

    monitoring_status["state"] = "running"
    log_monitoring_activity(
    event_type="monitor_started",
    description="Visa monitoring started successfully."
)
    print("Availability monitoring started.")

    return {
        "message": "Monitoring started successfully.",
        "state": "running"
    }


# ==========================================
# PAUSE MONITORING
# ==========================================

def pause_scheduler():

    if monitoring_status["state"] == "running":

        scheduler.pause_job("visa_availability_check")

        monitoring_status["state"] = "paused"
        log_monitoring_activity(
    event_type="monitor_paused",
    description="Visa monitoring paused."
)
        print("Availability monitoring paused.")

        return {
            "message": "Monitoring paused successfully.",
            "state": "paused"
        }

    return {
        "message": "Monitoring is not currently running.",
        "state": monitoring_status["state"]
    }


# ==========================================
# RESUME MONITORING
# ==========================================

def resume_scheduler():

    if monitoring_status["state"] == "connection_expired":

        return {
            "message": "Restore the connection before resuming.",
            "state": "connection_expired"
        }

    if monitoring_status["state"] != "paused":

        return {
            "message": "Monitoring is not paused.",
            "state": monitoring_status["state"]
        }

    initialize_scheduler()

    create_monitoring_job()

    job = scheduler.get_job("visa_availability_check")

    if job.next_run_time is None:
        scheduler.resume_job("visa_availability_check")

    monitoring_status["state"] = "running"
    log_monitoring_activity(
    event_type="monitor_resumed",
    description="Visa monitoring resumed successfully."
)
    print("Availability monitoring resumed.")

    return {
        "message": "Monitoring resumed successfully.",
        "state": "running"
    }


# ==========================================
# STOP MONITORING
# ==========================================

def stop_scheduler():

    if scheduler.running:

        if scheduler.get_job("visa_availability_check") is not None:
            scheduler.remove_job("visa_availability_check")

    monitoring_status["state"] = "stopped"
    log_monitoring_activity(
    event_type="monitor_stopped",
    description="Visa monitoring stopped."
)
    monitoring_status["state_before_expiry"] = "stopped"
    monitoring_status["last_error"] = None
    monitoring_status["connection_expired_at"] = None

    print("Availability monitoring stopped.")

    return {
        "message": "Monitoring stopped successfully.",
        "state": "stopped"
    }


# ==========================================
# CONNECTION EXPIRED
# ==========================================

def mark_connection_expired(reason="Provider connection expired."):

    if monitoring_status["state"] == "connection_expired":
        return

    monitoring_status["state_before_expiry"] = (
        monitoring_status["state"]
    )

    if scheduler.running:

        if scheduler.get_job("visa_availability_check") is not None:
            scheduler.pause_job("visa_availability_check")

    monitoring_status["state"] = "connection_expired"

    monitoring_status["last_error"] = reason

    monitoring_status["connection_expired_at"] = (
        datetime.now().isoformat()
    )

    log_monitoring_activity(
        event_type="connection_expired",
        description=f"Provider connection expired: {reason}"
    )

    print("WARNING: Provider connection expired.")
    print("Monitoring has been paused.")

# ==========================================
# CONNECTION RESTORED
# ==========================================

def restore_connection():

    if monitoring_status["state"] != "connection_expired":

        return {
            "message": "No expired connection needs restoration.",
            "state": monitoring_status["state"]
        }

    previous_state = monitoring_status["state_before_expiry"]

    if previous_state == "running":
        restored_state = "paused"
    else:
        restored_state = previous_state

    monitoring_status["state"] = restored_state

    monitoring_status["last_error"] = None

    monitoring_status["connection_expired_at"] = None

    monitoring_status["state_before_expiry"] = "stopped"
    log_monitoring_activity(
    event_type="connection_restored",
    description=f"Provider connection restored. Monitoring state: {restored_state}."
)

    print("Connection restored.")
    print("Monitoring state:", restored_state)

    return {
        "message": "Connection restored successfully.",
        "state": restored_state
    }


# ==========================================
# GET MONITORING STATUS
# ==========================================

def get_monitoring_status():

    return {
        "state": monitoring_status["state"],
        "last_check_time": monitoring_status["last_check_time"],
        "last_successful_check_time": (
            monitoring_status["last_successful_check_time"]
        ),
        "last_check_result": monitoring_status["last_check_result"],
        "last_error": monitoring_status["last_error"],
        "connection_expired_at": (
            monitoring_status["connection_expired_at"]
        )
    }


# ==========================================
# SHUTDOWN SCHEDULER
# ==========================================

def shutdown_scheduler():

    if scheduler.running:

        scheduler.shutdown(wait=False)

        monitoring_status["state"] = "stopped"

        print("Monitoring scheduler shut down.")
