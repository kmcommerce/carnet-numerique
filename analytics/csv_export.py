"""
CSV export helper — converts a list of dicts to a downloadable CSV.
"""
import csv
from io import StringIO

from django.http import HttpResponse


def to_csv_response(rows, filename_prefix="report"):
    """
    Convert a list of dicts to a CSV HTTP response.

    - Uses the keys of the first row as headers
    - Handles empty rows gracefully (returns CSV with just a comment)
    - Adds a Content-Disposition header to trigger browser download
    """
    if not rows:
        # Empty report — return CSV with a comment
        response = HttpResponse("No data available.\n", content_type="text/csv")
        response["Content-Disposition"] = (
            f'attachment; filename="{filename_prefix}_empty.csv"'
        )
        return response

    # Use first row's keys as headers
    headers = list(rows[0].keys())

    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=headers)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)

    from django.utils import timezone
    timestamp = timezone.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{filename_prefix}_{timestamp}.csv"

    response = HttpResponse(output.getvalue(), content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
