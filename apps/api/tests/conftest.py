import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "truck_routing.platform.settings")
django.setup(set_prefix=False)
