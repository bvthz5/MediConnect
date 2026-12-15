"""MediConnect Azure Functions Python v2 entry point registering all four worker blueprints."""

import azure.functions as func

from cancellation_worker.blueprint import bp as cancellation_bp
from notification_worker.blueprint import bp as notification_bp
from reminder_worker.blueprint import bp as reminder_bp
from waiting_list_worker.blueprint import bp as waiting_list_bp

app = func.FunctionApp()
app.register_functions(reminder_bp)
app.register_functions(cancellation_bp)
app.register_functions(notification_bp)
app.register_functions(waiting_list_bp)
