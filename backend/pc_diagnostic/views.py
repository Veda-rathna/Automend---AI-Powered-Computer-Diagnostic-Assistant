from rest_framework.decorators import api_view, parser_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.parsers import MultiPartParser, FormParser
from django.conf import settings
from django.http import FileResponse
from django.utils.text import get_valid_filename
from typing import Dict, List, Any, Optional
import random
import os
import uuid
import json
import logging
import platform
import time
from datetime import datetime
import csv
import math
import re

# Import hardware monitoring modules
from .hardware_monitor import HardwareMonitor
from .report_generator import ReportGenerator
from .hardware_hash import HardwareHashProtection
from .hardware_compatibility import HardwareCompatibilityChecker

# Import LLM provider factory
from .llm.factory import get_llm_provider, get_provider_info

logger = logging.getLogger(__name__)

# Initialize hardware monitor and report generator
hardware_monitor = HardwareMonitor()
hardware_compatibility = HardwareCompatibilityChecker()
report_generator = ReportGenerator()
hardware_hash_protection = HardwareHashProtection()

APP_VERSION = '2.2.0'
_STARTED_AT = time.time()


def _safe_child_path(directory, filename: str) -> Optional[str]:
    """
    Resolve ``filename`` inside ``directory``; return None if it would escape the
    directory (path traversal) or does not exist.
    """
    base = os.path.realpath(directory)
    candidate = os.path.realpath(os.path.join(base, os.path.basename(filename)))
    if os.path.dirname(candidate) != base or not os.path.isfile(candidate):
        return None
    return candidate


def _not_found(message: str) -> Response:
    return Response({'success': False, 'error': message}, status=status.HTTP_404_NOT_FOUND)


# Offline (no-LLM) troubleshooting playbook: (keywords, steps)
OFFLINE_RECOMMENDATIONS = [
    (('blue screen', 'bsod', 'crash', 'restart', 'reboot'), [
        "**Note the Stop Code**: Write down the error code shown on the blue screen (e.g. MEMORY_MANAGEMENT)",
        "**Undo Recent Changes**: Uninstall recently added drivers, updates or software",
        "**Check System Files**: Run `sfc /scannow` and `DISM /Online /Cleanup-Image /RestoreHealth` as administrator",
        "**Test Memory**: Run Windows Memory Diagnostic (`mdsched.exe`)",
    ]),
    (('screen', 'display', 'flicker', 'monitor', 'lines'), [
        "**Update Graphics Drivers**: Check Device Manager for display adapter updates",
        "**Check Cable Connections**: Ensure monitor cables are securely connected",
        "**Adjust Refresh Rate**: Try lowering the display refresh rate",
        "**Test Different Monitor**: Connect to another display to isolate the issue",
    ]),
    (('slow', 'performance', 'lag', 'freeze', 'hang'), [
        "**Disk Cleanup**: Run Disk Cleanup and remove temporary files",
        "**Startup Programs**: Disable unnecessary startup programs in Task Manager",
        "**Malware Scan**: Run a full system antivirus scan",
    ]),
    (('wifi', 'internet', 'network', 'ethernet', 'connection'), [
        "**Restart Network Equipment**: Power-cycle your router/modem for 30 seconds",
        "**Reset Network Stack**: Run `ipconfig /flushdns` and `netsh winsock reset`, then restart",
        "**Update Network Driver**: Check Device Manager for network adapter updates",
        "**Run Troubleshooter**: Settings → Network & Internet → Network troubleshooter",
    ]),
    (('sound', 'audio', 'speaker', 'microphone', 'headphone', 'volume'), [
        "**Check Output Device**: Make sure the correct playback device is selected",
        "**Restart Audio Service**: Restart the 'Windows Audio' service",
        "**Update Audio Driver**: Reinstall or update the sound driver from Device Manager",
    ]),
    (('disk', 'drive', 'storage', 'ssd', 'hdd', 'space'), [
        "**Free Up Space**: Keep at least 15% of the system drive free",
        "**Check Disk Health**: Run `chkdsk /scan` and check SMART status",
        "**Back Up Data**: Back up important files now if the drive shows errors",
    ]),
    (('overheat', 'hot', 'temperature', 'fan', 'thermal'), [
        "**Clean Air Vents**: Remove dust from fans and vents",
        "**Improve Airflow**: Use the PC on a hard, flat surface",
        "**Check Fans**: Confirm all fans spin; replace noisy or stopped fans",
        "**Thermal Paste**: Have the CPU/GPU thermal paste replaced if the system is old",
    ]),
    (("won't turn on", 'not turning on', 'no power', 'dead', 'not starting'), [
        "**Check Power**: Try a different power outlet and cable",
        "**Drain Residual Power**: Unplug, hold the power button for 30 seconds, then retry",
        "**Listen for Beeps**: Note any beep codes or LED patterns at power-on",
        "**Service Center**: If nothing powers on, the PSU or motherboard may need professional repair",
    ]),
]

OFFLINE_DEFAULT_RECOMMENDATIONS = [
    "**System Update**: Ensure Windows is up to date",
    "**Driver Updates**: Check Device Manager for any driver issues",
    "**Event Viewer**: Check Windows Event Viewer for error messages",
    "**Safe Mode**: Test if the issue persists in Safe Mode",
]


def generate_mock_analysis(issue_description, telemetry_data):
    """Generate a mock diagnostic analysis when LLM server is unavailable"""
    
    # Analyze the telemetry data to provide a basic diagnosis
    analysis_sections = []
    cpu_usage = 0.0
    memory_usage = 0.0
    
    # System Overview
    system_info = telemetry_data.get('system_info', {})
    analysis_sections.append(f"""
## System Analysis for: {issue_description}

**System Information:**
- Platform: {system_info.get('platform', 'Unknown')}
- Processor: {system_info.get('processor', 'Unknown')}
- Architecture: {system_info.get('machine', 'Unknown')}
- Python Version: {system_info.get('python_version', 'Unknown')}
""")

    # CPU Analysis
    cpu_data = telemetry_data.get('cpu', {})
    if cpu_data:
        cpu_usage = _as_float(cpu_data.get('total_usage')) or 0.0
        analysis_sections.append(f"""
**CPU Analysis:**
- Current Usage: {cpu_usage:.1f}%
- Status: {'⚠️ High Usage' if cpu_usage > 80 else '✅ Normal' if cpu_usage < 50 else '⚡ Moderate Usage'}
""")

    # Memory Analysis
    memory_data = telemetry_data.get('memory', {})
    if memory_data:
        memory_usage = _as_float(memory_data.get('percentage')) or 0.0
        memory_total = _as_float(memory_data.get('total')) or 0.0
        analysis_sections.append(f"""
**Memory Analysis:**
- Usage: {memory_usage:.1f}% ({memory_total / (1024**3):.1f} GB total)
- Status: {'⚠️ High Memory Usage' if memory_usage > 85 else '✅ Normal' if memory_usage < 70 else '⚡ Moderate Usage'}
""")

    # Basic Recommendations (first matching category wins)
    issue_lower = (issue_description or '').lower()
    recommendations = []
    if cpu_usage > 80:
        recommendations.append("**High CPU Usage Detected**: Check Task Manager for resource-intensive processes")
    if memory_usage > 85:
        recommendations.append("**High Memory Usage**: Close unnecessary applications or consider adding more RAM")

    for keywords, steps in OFFLINE_RECOMMENDATIONS:
        if any(keyword in issue_lower for keyword in keywords):
            recommendations.extend(steps)
            break
    else:
        recommendations.extend(OFFLINE_DEFAULT_RECOMMENDATIONS)

    # Combine all sections
    mock_response = "\n".join(analysis_sections)
    
    if recommendations:
        mock_response += "\n\n## Recommended Solutions:\n\n"
        mock_response += "\n".join(f"{i}. {step}" for i, step in enumerate(recommendations, start=1))
    
    mock_response += f"""

## Next Steps:
1. **Try the recommended solutions** in order of priority
2. **Monitor system performance** using the collected telemetry data
3. **Contact support** if issues persist with the detailed diagnostic report

---
*Note: This analysis was generated using offline diagnostic capabilities. The AI diagnostic service is currently unavailable (Gemini API → Local LLaMA → Offline mode).*
"""
    
    return mock_response


def estimate_repair_cost(input_text: str, is_hardware_issue: bool = False, hardware_component: str = None) -> Dict[str, Any]:
    """Estimate likely repair cost range based on issue text and detected component."""
    issue_text = f"{input_text or ''} {hardware_component or ''}".lower()

    cost_matrix = [
        ({'ram', 'memory', 'upgrade ram'}, {'min': 3000, 'max': 12000, 'currency': 'INR', 'reason': 'RAM replacement/upgrade and labor if required'}),
        ({'ssd', 'hdd', 'disk', 'storage', 'hard drive'}, {'min': 4000, 'max': 18000, 'currency': 'INR', 'reason': 'Storage replacement, OS migration/reinstall'}),
        ({'gpu', 'graphics', 'artifact', 'screen lines', 'display card'}, {'min': 15000, 'max': 85000, 'currency': 'INR', 'reason': 'GPU repair/replacement depending on model'}),
        ({'screen', 'display', 'lcd', 'panel', 'monitor'}, {'min': 7000, 'max': 35000, 'currency': 'INR', 'reason': 'Display panel/cable diagnostics and replacement'}),
        ({'motherboard', 'mainboard', 'no power', 'not turning on'}, {'min': 12000, 'max': 60000, 'currency': 'INR', 'reason': 'Board-level diagnostics and component replacement'}),
        ({'fan', 'overheat', 'thermal', 'heating', 'temperature'}, {'min': 1500, 'max': 9000, 'currency': 'INR', 'reason': 'Cooling cleanup, thermal paste, fan replacement'}),
        ({'battery', 'charging'}, {'min': 2500, 'max': 12000, 'currency': 'INR', 'reason': 'Battery replacement and charging circuit checks'}),
        ({'driver', 'software', 'windows update', 'performance', 'slow', 'malware'}, {'min': 0, 'max': 4000, 'currency': 'INR', 'reason': 'Software troubleshooting may be free or low-cost'}),
    ]

    for keywords, estimate in cost_matrix:
        if any(keyword in issue_text for keyword in keywords):
            return {
                'applies': True,
                'estimated_min': estimate['min'],
                'estimated_max': estimate['max'],
                'currency': estimate['currency'],
                'reason': estimate['reason'],
                'confidence': 'medium',
                'service_required': is_hardware_issue,
                'note': 'Actual pricing varies by city, brand, and parts availability in India.'
            }

    if is_hardware_issue:
        return {
            'applies': True,
            'estimated_min': 3000,
            'estimated_max': 15000,
            'currency': 'INR',
            'reason': 'General hardware diagnostics and repair labor',
            'confidence': 'low',
            'service_required': True,
            'note': 'Actual pricing varies by city, brand, and parts availability in India.'
        }

    return {
        'applies': True,
        'estimated_min': 0,
        'estimated_max': 2500,
        'currency': 'INR',
        'reason': 'Likely software fix with minimal or no parts cost',
        'confidence': 'low',
        'service_required': False,
        'note': 'Actual pricing varies by city and support provider in India.'
    }


def add_cost_to_prediction(prediction: str, cost_estimate: Dict[str, Any]) -> str:
    """Append repair pricing details to chatbot output if not already present."""
    if not prediction or not cost_estimate.get('applies'):
        return prediction

    # Avoid duplicating if the model already included clear pricing text.
    if re.search(r"\b(price|cost|estimated\s+cost|repair\s+cost|inr|rupees)\b|\$\s*\d+|₹\s*\d+", prediction, re.IGNORECASE):
        return prediction

    min_cost = cost_estimate.get('estimated_min')
    max_cost = cost_estimate.get('estimated_max')
    currency = cost_estimate.get('currency', 'INR')
    reason = cost_estimate.get('reason', '')
    note = cost_estimate.get('note', '')

    cost_block = (
        f"\n\n**Estimated Repair Price:**\n"
        f"- Approximate range: {min_cost:,}-{max_cost:,} {currency}\n"
        f"- Includes: {reason}\n"
        f"- Note: {note}"
    )
    return prediction + cost_block


@api_view(['POST'])
def diagnose(request):
    """
    AI-driven PC diagnostic endpoint
    Accepts a query and returns a diagnostic message
    """
    query = request.data.get('query', '')
    
    if not query:
        return Response(
            {'error': 'Query is required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Simulate AI diagnostic responses
    diagnostics = [
        f"Analyzing your issue: '{query}'. Based on my assessment, this could be related to system resources.",
        f"I've processed your query: '{query}'. Consider checking your disk space and memory usage.",
        f"Regarding '{query}': I recommend running a system scan and updating your drivers.",
        f"Your query '{query}' suggests a possible software conflict. Try restarting the affected application.",
        f"After analyzing '{query}', I suggest clearing your cache and temporary files.",
    ]
    
    response_message = random.choice(diagnostics)
    
    return Response({
        'query': query,
        'diagnosis': response_message,
        'timestamp': request.data.get('timestamp', None)
    })


DIAGNOSTIC_SYSTEM_PROMPT = """You are an AI PC Diagnostic Expert. Analyze real-time telemetry data to distinguish hardware from software issues.

CORE RULES:
1. Base diagnosis ONLY on provided telemetry data - show specific metrics
2. Classify issue as HARDWARE or SOFTWARE
3. Generate MCP tasks ONLY for SOFTWARE issues that can be fixed programmatically
4. For HARDWARE issues: skip MCP tasks, recommend service center
5. Include estimated repair price when a fix may involve paid parts, labor, or service

HARDWARE INDICATORS:
- Abnormal temps (CPU >85°C, GPU >80°C)
- SMART errors, bad sectors
- Component not detected (PCI, display)
- Issues persist in Safe Mode/BIOS
- Physical damage symptoms

SOFTWARE INDICATORS:
- Normal hardware metrics but instability
- Event Viewer errors (drivers, apps)
- Started after update/installation
- Resolves in Safe Mode
- High CPU/RAM by specific process

RESPONSE FORMAT:

**Diagnosis Summary:**
- Issue Type: [HARDWARE / SOFTWARE]
- Root Cause: [specific component/service]
- Key Telemetry: [show only issue-relevant metrics with values]
- Confidence: [High/Medium/Low]
- Estimated Repair Price: [amount/range with currency, or say No cost if likely free]

**Analysis:**
Explain correlation between symptoms and telemetry data.

**If SOFTWARE:**
✅ Automated fixes available
[Manual steps user can try]

I'll run automated diagnostics to:
- [What will be checked/fixed]

<MCP_TASKS>
{
  "issue_type": "software",
  "tasks": [
    "Specific system-level diagnostic 1",
    "Specific system-level diagnostic 2"
  ],
  "summary": "Automated software diagnostics"
}
</MCP_TASKS>

**If HARDWARE:**
⚠️ HARDWARE FAILURE DETECTED
- Component: [specific part]
- Why Hardware: [telemetry evidence]
- User Actions:
  1. [Physical check if safe]
  2. [Testing steps]
  3. Service center required

<MCP_TASKS>
{
  "issue_type": "hardware",
  "tasks": [],
  "summary": "Hardware issue - automated tasks skipped",
  "hardware_component": "[component]",
  "service_required": true
}
</MCP_TASKS>

EXAMPLES:

Ex1: "Computer slow" | Telemetry: Disk 100% by Windows Update, CPU 45°C, RAM 92%
→ SOFTWARE (process bottleneck)
→ Generate MCP tasks: Clear update cache, optimize services
→ Show: Disk usage metrics only

Ex2: "Screen has lines" | Telemetry: GPU 42°C, no driver errors, artifacts in BIOS
→ HARDWARE (GPU/LCD failure)
→ NO MCP tasks
→ Recommend: External monitor test, service center
→ Show: GPU/display metrics only

Focus on issue-specific telemetry only. Be decisive. Provide actionable next steps."""

HARDWARE_KEYWORDS = [
    'screen', 'display', 'monitor', 'lines', 'artifacts', 'flickering',
    'dead pixel', "won't turn on", 'not turning on', 'no power', 'beeping', 'clicking',
    'overheat', 'burning smell', 'physical damage', 'broken', 'cracked',
]

# Telemetry larger than this (characters of JSON) is summarised before going to the LLM
MAX_TELEMETRY_PROMPT_CHARS = 20000


def _summarize_telemetry(telemetry_data: Dict[str, Any]) -> str:
    """Return telemetry as JSON, shrinking it if it would bloat the prompt."""
    telemetry_json = json.dumps(telemetry_data, indent=2, default=str)
    if len(telemetry_json) <= MAX_TELEMETRY_PROMPT_CHARS:
        return telemetry_json

    logger.info("Telemetry is large (%d chars); sending a summary to the LLM", len(telemetry_json))
    disk = telemetry_data.get('disk', {})
    summary = {
        'timestamp': telemetry_data.get('timestamp'),
        'system_info': telemetry_data.get('system_info'),
        'cpu': {
            'total_usage': (telemetry_data.get('cpu') or {}).get('total_usage'),
            'per_cpu_usage': 'omitted for brevity',
        },
        'memory': telemetry_data.get('memory'),
        'disk': 'omitted for brevity' if len(str(disk)) > 1000 else disk,
        'issue_specific': telemetry_data.get('issue_specific'),
        'note': 'Full telemetry data available in generated report',
    }
    return json.dumps(summary, indent=2, default=str)


def parse_mcp_tasks(prediction: str) -> Dict[str, Any]:
    """Extract the JSON inside <MCP_TASKS>...</MCP_TASKS>, or {} if absent/invalid."""
    match = re.search(r'<MCP_TASKS>(.*?)</MCP_TASKS>', prediction or '', re.DOTALL | re.IGNORECASE)
    if not match:
        return {}
    raw = match.group(1).strip()
    # Models sometimes wrap the JSON in a ```json fence
    raw = re.sub(r'^```(?:json)?\s*|\s*```$', '', raw).strip()
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError as exc:
        logger.warning("Could not parse MCP_TASKS block: %s", exc)
        return {}


def looks_like_hardware_issue(input_text: str, telemetry_data: Dict[str, Any]) -> bool:
    """Keyword + telemetry heuristic used when no LLM classification is available."""
    text = (input_text or '').lower()
    if any(keyword in text for keyword in HARDWARE_KEYWORDS):
        return True
    cpu_temp = _as_float((telemetry_data.get('cpu') or {}).get('temperature'))
    return cpu_temp is not None and cpu_temp > 85


def _as_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _hardware_issue_details(component: str, recommendation: str) -> Dict[str, Any]:
    return {
        'component': component,
        'requires_service': True,
        'navigation_options': {
            'service_center': {
                'label': 'Find Nearby Service Centers',
                'description': 'Locate authorized repair centers near your location',
                'action': 'navigate_to_service_centers',
                'icon': 'location',
            },
            'hardware_protection': {
                'label': 'Hardware Protection',
                'description': 'Generate hardware fingerprint to verify component authenticity',
                'action': 'navigate_to_hardware_protection',
                'icon': 'shield',
            },
        },
        'recommendation': recommendation,
    }


def _telemetry_summary(telemetry_data: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'timestamp': telemetry_data.get('timestamp'),
        'system': (telemetry_data.get('system_info') or {}).get('platform'),
        'cpu_usage': (telemetry_data.get('cpu') or {}).get('total_usage'),
        'memory_usage': (telemetry_data.get('memory') or {}).get('percentage'),
        'issue_specific_data': list((telemetry_data.get('issue_specific') or {}).keys()),
    }


@api_view(['POST'])
def predict(request):
    """
    Diagnose a PC problem with the configured LLM, using live system telemetry.

    Request Body:
        {
            "input_text": "User's problem description",
            "telemetry_data": {...},   // Optional: pre-collected telemetry
            "generate_report": true    // Optional: write a downloadable JSON report
        }

    The response always has success=true when a diagnosis was produced. When
    every LLM provider is unavailable, an offline rule-based analysis is used
    and ``ai_provider`` is "Offline Mock Engine".
    """
    input_text = str(request.data.get('input_text', '') or '').strip()
    provided_telemetry = request.data.get('telemetry_data')
    generate_report = bool(request.data.get('generate_report', False))

    if not input_text:
        return Response(
            {'success': False, 'error': 'No input provided. Please provide input_text in the request body.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        session_id = str(uuid.uuid4())
        if isinstance(provided_telemetry, dict) and provided_telemetry:
            telemetry_data = provided_telemetry
        else:
            telemetry_data = hardware_monitor.get_system_health(input_text)

        user_prompt = (
            f"\nUser Problem: {input_text}\n\n"
            f"System Telemetry Data:\n{_summarize_telemetry(telemetry_data)}\n\n"
            "Please provide a comprehensive diagnosis and solution based on this real-time system data.\n"
        )
        full_prompt = f"{DIAGNOSTIC_SYSTEM_PROMPT}\n\n{user_prompt}"

        try:
            provider = get_llm_provider()
            llm_result = provider.complete(prompt=full_prompt, temperature=0.7, max_tokens=4000)
            prediction = llm_result.get('content') or ''
            if not prediction.strip():
                raise RuntimeError('No content in model response')
            provider_name = provider.get_provider_name()
            model_used = llm_result.get('model')
            finish_reason = llm_result.get('finish_reason')
            usage = llm_result.get('usage', {})
            metadata = llm_result.get('metadata', {})

            mcp_data = parse_mcp_tasks(prediction)
            is_hardware_issue = mcp_data.get('issue_type') == 'hardware'
            hardware_component = mcp_data.get('hardware_component') or 'Unknown Component'
            recommendation = (
                'This issue requires professional hardware service. Use the buttons below to '
                'find service centers or protect your hardware identity.'
            )
        except Exception as provider_error:
            logger.warning("LLM unavailable, using offline diagnostic engine: %s", provider_error)
            prediction = generate_mock_analysis(input_text, telemetry_data)
            provider_name = 'Offline Mock Engine'
            model_used = 'Offline Diagnostic Engine'
            finish_reason = 'offline_mode'
            usage = {'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0}
            metadata = {'provider': 'Offline Mock', 'id': '', 'created': '', 'object': '', 'system_fingerprint': ''}
            is_hardware_issue = looks_like_hardware_issue(input_text, telemetry_data)
            hardware_component = 'Suspected Hardware Component'
            recommendation = (
                'This appears to be a hardware-related issue. Use the buttons below to find '
                'service centers or protect your hardware identity.'
            )

        cost_estimate = estimate_repair_cost(
            input_text, is_hardware_issue, hardware_component if is_hardware_issue else None
        )
        prediction = add_cost_to_prediction(prediction, cost_estimate)

        response_data = {
            'success': True,
            'message': prediction,
            'prediction': prediction,
            'model': model_used,
            'ai_provider': provider_name,
            'finish_reason': finish_reason,
            'session_id': session_id,
            'is_hardware_issue': is_hardware_issue,
            'telemetry_collected': True,
            'telemetry_summary': _telemetry_summary(telemetry_data),
            'repair_cost_estimate': cost_estimate,
            'usage': usage,
            'metadata': metadata,
            'mcp_execution': {
                'executed': False,
                'note': 'MCP task execution disabled for performance',
            },
        }

        if is_hardware_issue:
            response_data['hardware_issue_details'] = _hardware_issue_details(hardware_component, recommendation)

        if generate_report:
            try:
                json_filename, _ = report_generator.generate_json_report(
                    input_text, telemetry_data, prediction, session_id
                )
                response_data['reports'] = {
                    'json': {
                        'filename': json_filename,
                        'download_url': f'/api/download_report/{json_filename}/',
                    }
                }
            except Exception as report_error:
                logger.exception("Report generation failed")
                response_data['report_error'] = f"Failed to generate reports: {report_error}"

        return Response(response_data)

    except Exception as outer_error:
        logger.exception("Unexpected error in predict endpoint")
        return Response(
            {
                'success': False,
                'error': f'Unexpected error: {outer_error}',
                'type': type(outer_error).__name__,
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(['GET'])
def health_check(request):
    """
    Lightweight status endpoint used by the frontend status badge and for monitoring.
    Does not call the LLM, so it is always fast.
    """
    return Response({
        'success': True,
        'status': 'ok',
        'version': APP_VERSION,
        'uptime_seconds': round(time.time() - _STARTED_AT, 1),
        'platform': platform.system(),
        'llm': get_provider_info(),
    })


@api_view(['POST'])
@parser_classes([MultiPartParser, FormParser])
def upload_file(request):
    """Handle file uploads (saved under MEDIA_ROOT/uploads with a unique, sanitised name)."""
    upload = request.FILES.get('file')
    if upload is None or not upload.name:
        return Response({'success': False, 'error': 'No file provided'}, status=status.HTTP_400_BAD_REQUEST)

    if upload.size > settings.MAX_UPLOAD_SIZE:
        return Response(
            {'success': False, 'error': f'File too large (max {settings.MAX_UPLOAD_SIZE // (1024 * 1024)} MB)'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        upload_dir = os.path.join(settings.MEDIA_ROOT, 'uploads')
        os.makedirs(upload_dir, exist_ok=True)

        safe_name = get_valid_filename(os.path.basename(upload.name)) or 'upload'
        stored_name = f"{uuid.uuid4().hex[:8]}_{safe_name}"
        with open(os.path.join(upload_dir, stored_name), 'wb') as destination:
            for chunk in upload.chunks():
                destination.write(chunk)

        return Response({
            'success': True,
            'message': f'File {safe_name} uploaded successfully',
            'filename': stored_name,
        })
    except Exception as e:
        logger.exception("Upload failed")
        return Response({'success': False, 'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def download_report(request, filename):
    """Download a generated diagnostic report."""
    file_path = _safe_child_path(report_generator.reports_folder, filename)
    if not file_path:
        return _not_found('Report not found')
    return FileResponse(open(file_path, 'rb'), as_attachment=True, filename=os.path.basename(file_path))


@api_view(['GET'])
def list_reports(request):
    """List available diagnostic reports"""
    try:
        available_reports = report_generator.get_available_reports()
        return Response({
            'success': True,
            'reports': available_reports,
            'total_reports': len(available_reports)
        })
    except Exception as e:
        logger.exception("Listing reports failed")
        return Response({
            'success': False,
            'error': f'Failed to list reports: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def get_telemetry(request):
    """Get current system telemetry without AI analysis"""
    try:
        issue_description = request.GET.get('issue', 'general')
        telemetry_data = hardware_monitor.get_system_health(issue_description)

        return Response({
            'success': True,
            'telemetry_data': telemetry_data,
            'timestamp': telemetry_data.get('timestamp')
        })
    except Exception as e:
        logger.exception("Telemetry collection failed")
        return Response({
            'success': False,
            'error': f'Failed to collect telemetry: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# Used when the user leaves the password empty. Kept for backward compatibility
# with .hwh files created by earlier versions; users are encouraged to set their own.
DEFAULT_HASH_PASSWORD = 'default_password'


def _hash_password(request) -> str:
    password = request.data.get('password') or ''
    return str(password) if str(password).strip() else DEFAULT_HASH_PASSWORD


@api_view(['POST'])
def generate_hardware_hash(request):
    """
    Generate encrypted hardware hash file

    Request Body:
        {
            "password": "optional_custom_password"
        }

    Response:
        {
            "success": true,
            "hardware_hash": "hash_string",
            "download_url": "/api/download_hardware_hash/filename/"
        }
    """
    try:
        password = _hash_password(request)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        hostname = get_valid_filename(platform.node()) or 'pc'
        filename = f"hardware_hash_{hostname}_{timestamp}.hwh"

        hash_dir = os.path.join(settings.MEDIA_ROOT, 'hardware_hashes')
        os.makedirs(hash_dir, exist_ok=True)
        output_path = os.path.join(hash_dir, filename)

        result = hardware_hash_protection.create_hardware_hash_file(output_path, password)

        if result.get('success'):
            return Response({
                'success': True,
                'filename': filename,
                'file_size': result.get('file_size'),
                'hardware_hash': result.get('hardware_hash'),
                'created': result.get('created'),
                'components_captured': result.get('components_captured'),
                'used_default_password': password == DEFAULT_HASH_PASSWORD,
                'download_url': f'/api/download_hardware_hash/{filename}/'
            })
        return Response({
            'success': False,
            'error': result.get('error', 'Unknown error occurred')
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    except Exception as e:
        logger.exception("Hardware hash generation failed")
        return Response({
            'success': False,
            'error': f'Failed to generate hardware hash: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@parser_classes([MultiPartParser, FormParser])
def analyze_hardware_hash(request):
    """
    Analyze uploaded hardware hash file and compare with current hardware

    Request:
        - file: Hardware hash file (.hwh)
        - password: Password for decryption (optional)
    """
    upload = request.FILES.get('file')
    if upload is None:
        return Response({'success': False, 'error': 'No file provided'}, status=status.HTTP_400_BAD_REQUEST)
    if upload.size > settings.MAX_UPLOAD_SIZE:
        return Response({'success': False, 'error': 'File too large'}, status=status.HTTP_400_BAD_REQUEST)

    upload_dir = os.path.join(settings.MEDIA_ROOT, 'temp_uploads')
    os.makedirs(upload_dir, exist_ok=True)
    # Unique temp name: avoids clashes between concurrent uploads and path tricks in file names
    temp_file_path = os.path.join(upload_dir, f"{uuid.uuid4().hex}.hwh")

    try:
        with open(temp_file_path, 'wb') as destination:
            for chunk in upload.chunks():
                destination.write(chunk)

        analysis_result = hardware_hash_protection.analyze_hardware_hash_file(
            temp_file_path, _hash_password(request)
        )

        if analysis_result.get('success'):
            comparison = analysis_result.get('comparison') or {}
            return Response({
                'success': True,
                'comparison': comparison,
                'file_info': comparison.get('file_info'),
                'summary': comparison.get('summary')
            })
        # Wrong password / corrupted file is a client error, not a server error
        return Response({
            'success': False,
            'error': analysis_result.get('error', 'Analysis failed')
        }, status=status.HTTP_400_BAD_REQUEST)

    except Exception as e:
        logger.exception("Hardware hash analysis failed")
        return Response({
            'success': False,
            'error': f'Failed to analyze hardware hash: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    finally:
        try:
            os.remove(temp_file_path)
        except OSError:
            pass


@api_view(['GET'])
def download_hardware_hash(request, filename):
    """Download generated hardware hash file"""
    hash_dir = os.path.join(settings.MEDIA_ROOT, 'hardware_hashes')
    file_path = _safe_child_path(hash_dir, filename)
    if not file_path:
        return _not_found('Hardware hash file not found')
    return FileResponse(open(file_path, 'rb'), as_attachment=True, filename=os.path.basename(file_path))


def calculate_distance(lat1, lon1, lat2, lon2):
    """
    Calculate distance between two points using Haversine formula
    Returns distance in kilometers
    """
    # Convert to radians
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    
    # Haversine formula
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    c = 2 * math.asin(math.sqrt(a))
    
    # Earth radius in kilometers
    r = 6371
    
    return c * r


@api_view(['POST'])
def get_nearby_service_centers(request):
    """
    Get nearby service centers based on user location
    
    Request Body:
        {
            "latitude": 13.0827,
            "longitude": 80.2707,
            "radius_km": 30,  // Optional, defaults to 30km
            "brand": "Dell"    // Optional, filter by brand
        }
    
    Response:
        {
            "success": true,
            "user_location": {"latitude": x, "longitude": y},
            "total_centers": 5,
            "service_centers": [...]
        }
    """
    try:
        # Get user location from request
        user_lat = request.data.get('latitude')
        user_lon = request.data.get('longitude')
        radius_km = request.data.get('radius_km', 30)
        brand_filter = request.data.get('brand')
        
        if user_lat is None or user_lon is None:
            return Response({
                'success': False,
                'error': 'Latitude and longitude are required'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            user_lat = float(user_lat)
            user_lon = float(user_lon)
            radius_km = min(max(float(radius_km), 1.0), 500.0)
        except (TypeError, ValueError):
            return Response({
                'success': False,
                'error': 'Invalid latitude, longitude, or radius values'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Read service centers from CSV
        csv_path = os.path.join(settings.BASE_DIR.parent, 'service_centers.csv')
        
        if not os.path.exists(csv_path):
            return Response({
                'success': False,
                'error': 'Service centers database not found'
            }, status=status.HTTP_404_NOT_FOUND)
        
        service_centers = []
        
        with open(csv_path, 'r', encoding='utf-8') as file:
            csv_reader = csv.DictReader(file)
            
            for row in csv_reader:
                # Skip if brand filter is applied and doesn't match
                if brand_filter and row['Brand'].lower() != brand_filter.lower():
                    continue
                
                # Skip if latitude or longitude is missing
                if not row.get('Latitude') or not row.get('Longitude'):
                    continue
                
                try:
                    center_lat = float(row['Latitude'])
                    center_lon = float(row['Longitude'])
                    
                    # Calculate distance
                    distance = calculate_distance(user_lat, user_lon, center_lat, center_lon)
                    
                    # Include only centers within the specified radius
                    if distance <= radius_km:
                        service_centers.append({
                            'brand': row['Brand'],
                            'name': row['Name'],
                            'phone': row['Phone'],
                            'address': row['Address'],
                            'city': row['City'],
                            'latitude': center_lat,
                            'longitude': center_lon,
                            'distance_km': round(distance, 2)
                        })
                
                except (ValueError, KeyError) as e:
                    # Skip invalid rows
                    continue
        
        # Sort by distance
        service_centers.sort(key=lambda x: x['distance_km'])
        
        return Response({
            'success': True,
            'user_location': {
                'latitude': user_lat,
                'longitude': user_lon
            },
            'radius_km': radius_km,
            'total_centers': len(service_centers),
            'service_centers': service_centers,
            'brands_available': list(set([center['brand'] for center in service_centers]))
        })
        
    except Exception as e:
        return Response({
            'success': False,
            'error': f'Failed to fetch service centers: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def scan_hardware_specs(request):
    """
    Scan and return detailed hardware specifications for compatibility checking
    """
    try:
        specs = hardware_compatibility.get_detailed_hardware_specs()
        
        # Calculate power requirements
        power_info = hardware_compatibility.calculate_power_requirements(specs)
        specs['power_requirements'] = power_info
        
        return Response({
            'success': True,
            'hardware_specs': specs,
            'detected_fields': _get_detected_fields(specs),
            'missing_fields': _get_missing_fields(specs),
        })
        
    except Exception as e:
        return Response({
            'success': False,
            'error': f'Failed to scan hardware: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
def check_upgrade_compatibility(request):
    """
    Check if a proposed upgrade is compatible with existing hardware
    """
    try:
        # Get current system specs
        current_system = request.data.get('current_system', {})
        proposed_upgrade = request.data.get('proposed_upgrade', {})
        user_inputs = request.data.get('user_inputs', {})
        
        # If no current system provided, scan it
        if not current_system:
            current_system = hardware_compatibility.get_detailed_hardware_specs()
        
        # Merge user inputs into current system
        complete_system = _merge_dict_deep(current_system, user_inputs)
        
        # Build compatibility analysis prompt
        compatibility_prompt = f"""
You are a PC hardware compatibility expert. Analyze this upgrade scenario:

**Current System:**
```json
{json.dumps(complete_system, indent=2)}
```

**Proposed Upgrade:**
```json
{json.dumps(proposed_upgrade, indent=2)}
```

Please analyze and provide:

1. **Compatibility Status**: Is this upgrade compatible? (YES/NO/PARTIAL)

2. **Detailed Analysis**: 
   - Physical compatibility (sockets, slots, dimensions)
   - Power requirements (PSU adequacy)
   - Potential bottlenecks
   - BIOS/firmware considerations
   - Cooling requirements

3. **Warnings**: List any compatibility issues or concerns

4. **Recommendations**: 
   - Better alternatives if available
   - What else needs upgrading
   - Budget-friendly options

5. **Performance Estimate**: Expected performance improvement (percentage or qualitative)

6. **Installation Notes**: Any special installation requirements

Provide your response in a structured format with clear sections.
"""
        
        # Use LLM to analyze compatibility
        llm_provider = get_llm_provider()
        result = llm_provider.complete(compatibility_prompt, temperature=0.7, max_tokens=4000)
        
        # Parse the response
        analysis = result.get('content', 'Analysis completed')
        
        # Extract compatibility status from response
        status_match = re.search(r'compatibility\s+status\**\s*:?\**\s*(YES|NO|PARTIAL)', analysis, re.IGNORECASE)
        compatibility_status = status_match.group(1).upper() if status_match else 'UNKNOWN'
        is_compatible = compatibility_status == 'YES' 
        has_warnings = 'WARNING' in analysis.upper() or 'ISSUE' in analysis.upper()
        
        return Response({
            'success': True,
            'compatible': is_compatible,
            'compatibility_status': compatibility_status,
            'has_warnings': has_warnings,
            'analysis': analysis,
            'current_system': complete_system,
            'proposed_upgrade': proposed_upgrade,
            'llm_provider': llm_provider.get_provider_name(),
        })
        
    except RuntimeError as e:
        # Raised when every LLM provider is unavailable
        logger.warning("%s: %s", "Failed to check compatibility", e)
        return Response({
            'success': False,
            'error': 'The AI service is unavailable. Configure GEMINI_API_KEY or start the local LLaMA server, then try again.',
            'details': str(e),
        }, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    except Exception as e:
        logger.exception("Failed to check compatibility")
        return Response({
            'success': False,
            'error': f'Failed to check compatibility: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
def get_upgrade_recommendations(request):
    """
    Get AI-powered upgrade recommendations based on current system and budget
    """
    try:
        current_system = request.data.get('current_system', {})
        try:
            budget = float(request.data.get('budget') or 0)
        except (TypeError, ValueError):
            return Response({'success': False, 'error': 'Budget must be a number'},
                            status=status.HTTP_400_BAD_REQUEST)
        upgrade_goal = request.data.get('goal', 'general performance')
        user_inputs = request.data.get('user_inputs', {})
        
        # If no current system provided, scan it
        if not current_system:
            current_system = hardware_compatibility.get_detailed_hardware_specs()
        
        # Merge user inputs
        complete_system = _merge_dict_deep(current_system, user_inputs)
        
        # Build recommendation prompt
        recommendation_prompt = f"""
You are a PC hardware upgrade consultant for the Indian market. Based on this system, provide upgrade recommendations:

**Current System:**
```json
{json.dumps(complete_system, indent=2)}
```

**Budget**: ₹{budget:,.0f} INR (Indian Rupees)
**Upgrade Goal**: {upgrade_goal}

Please provide:

1. **Priority Upgrades**: What should be upgraded first and why?

2. **Specific Component Recommendations**: 
   - Exact models/specifications available in India
   - Expected price range in INR
   - Why this component

3. **Budget Allocation**: How to split the ₹{budget:,.0f} budget across components

4. **Compatibility Notes**: Ensure all recommendations are compatible

5. **Expected Performance Gains**: What improvements to expect

6. **Future-Proofing**: How long will these upgrades last?

7. **Alternative Options**: 
   - Budget-friendly alternatives available in India
   - Premium options if budget allows

8. **Where to Buy**: Mention reliable Indian retailers (Amazon.in, Flipkart, MDComputers, Vedant Computers, etc.)

Provide practical, specific recommendations with current Indian market prices and availability.
"""
        
        # Use LLM to generate recommendations
        llm_provider = get_llm_provider()
        result = llm_provider.complete(recommendation_prompt, temperature=0.7, max_tokens=4000)
        
        recommendations = result.get('content', 'Recommendations generated')
        
        return Response({
            'success': True,
            'recommendations': recommendations,
            'current_system': complete_system,
            'budget': budget,
            'goal': upgrade_goal,
            'llm_provider': llm_provider.get_provider_name(),
        })
        
    except RuntimeError as e:
        # Raised when every LLM provider is unavailable
        logger.warning("%s: %s", "Failed to generate recommendations", e)
        return Response({
            'success': False,
            'error': 'The AI service is unavailable. Configure GEMINI_API_KEY or start the local LLaMA server, then try again.',
            'details': str(e),
        }, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    except Exception as e:
        logger.exception("Failed to generate recommendations")
        return Response({
            'success': False,
            'error': f'Failed to generate recommendations: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def _get_detected_fields(specs: Dict[str, Any]) -> List[str]:
    """Get list of successfully detected hardware fields"""
    detected = []
    
    def check_dict(d, prefix=''):
        for key, value in d.items():
            full_key = f"{prefix}.{key}" if prefix else key
            if isinstance(value, dict):
                check_dict(value, full_key)
            elif value is not None and value != '' and value != []:
                detected.append(full_key)
    
    check_dict(specs)
    return detected


def _get_missing_fields(specs: Dict[str, Any]) -> List[str]:
    """Get list of fields that need user input"""
    missing = []
    
    # Important fields that are typically None and need user input
    important_fields = [
        'psu.wattage',
        'psu.efficiency',
        'case.form_factor',
        'case.gpu_clearance_mm',
        'motherboard.ram_slots',
        'motherboard.max_ram_gb',
    ]
    
    def get_nested_value(d, path):
        keys = path.split('.')
        value = d
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
            else:
                return None
        return value
    
    for field in important_fields:
        value = get_nested_value(specs, field)
        if value is None or value == '':
            missing.append(field)
    
    return missing


def _merge_dict_deep(base: Dict, updates: Dict) -> Dict:
    """Deep merge two dictionaries"""
    result = base.copy()
    
    for key, value in updates.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _merge_dict_deep(result[key], value)
        else:
            result[key] = value
    
    return result

