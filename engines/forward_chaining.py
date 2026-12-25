"""
Forward-Chaining Inference Engine (from ISP543 FWD CHAINING.py)
Integrated with user-friendly symptom questions for TECHCARE Web UI.
Supports AND (if), OR (if_any), NOT (if_not), automatic reclassification chaining,
and persistent Expert Workspace rule overrides.
"""
import copy

BASE_RULES = [
    # PROBLEM 1: CANNOT TURN ON (CT1-CT14)
    {
        'id': 'CT1', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'indicator_off', 'connection_loose'],
        'question': 'The computer cannot turn on, the power indicator is off, and the power connection is loose.',
        'cause': 'Loose or damaged power connection',
        'action': 'Check power connections.',
    },
    {
        'id': 'CT2', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'indicator_off'],
        'if_any': ['cable_damaged', 'adapter_damaged'],
        'question': 'The power indicator is off and the power cable or adapter looks damaged.',
        'cause': 'Damaged power cable or adapter',
        'action': 'Inspect cable and adapter.',
    },
    {
        'id': 'CT3', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'indicator_off', 'connection_fine'],
        'question': 'The power indicator is off even though the power connection is secure.',
        'cause': 'Adapter not supplying power',
        'action': 'Try another outlet, bypass the power strip, and test a known working adapter.',
    },
    {
        'id': 'CT4', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'indicator_off'],
        'question': 'The computer cannot turn on and the power indicator is off.',
        'cause': '',
        'action': 'Disconnect all external devices.',
    },
    {
        'id': 'CT5', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'indicator_off', 'basic_checks_failed'],
        'question': 'Basic power checks (cable, outlet, external devices) failed and the indicator is still off.',
        'cause': '',
        'action': 'Perform a hard reset; contact technical support if needed.',
    },
    {
        'id': 'CT6', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'indicator_on', 'screen_blank'],
        'question': 'The power indicator is ON, but the screen remains blank.',
        'cause': 'Problem should be reclassified as No Display',
        'action': 'Continue troubleshooting under the No Display category.',
        'reclassify': 'no_display',
        'reclassify_slug': 'no-display',
    },
    {
        'id': 'CT7', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'has_removable_battery', 'powers_on_without_battery'],
        'question': 'The laptop has a removable battery and powers on when the battery is removed.',
        'cause': 'Battery related problem',
        'action': 'Contact support.',
    },
    {
        'id': 'CT8', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'indicator_blinking'],
        'question': 'The computer cannot turn on and the power indicator is blinking.',
        'cause': 'Hardware component malfunction',
        'action': 'Disconnect external devices, perform a hard reset, run diagnostics, and contact tech support.',
    },
    {
        'id': 'CT9', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'desktop', 'psu_led_off'],
        'question': 'This is a desktop PC and the PSU BIST test LED stays off.',
        'cause': 'Faulty power supply',
        'action': 'Contact support.',
    },
    {
        'id': 'CT10', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'desktop', 'psu_led_on'],
        'question': 'This is a desktop PC and the PSU BIST test LED turns on.',
        'cause': 'PSU working',
        'action': 'Perform an RTC reset.',
    },
    {
        'id': 'CT11', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'battery_not_charged_long'],
        'question': 'The battery has not been charged for a long time.',
        'cause': '',
        'action': 'Connect power and charge overnight.',
    },
    {
        'id': 'CT12', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'diagnostic_failed'],
        'question': 'Hardware diagnostics showed a Failed result.',
        'cause': 'Hardware malfunction',
        'action': 'Contact technical support.',
    },
    {
        'id': 'CT13', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'diagnostic_passed'],
        'question': 'Hardware diagnostics passed, but the computer still cannot turn on.',
        'cause': 'Battery or power related',
        'action': 'Repeat troubleshooting with a known good adapter.',
    },
    {
        'id': 'CT14', 'topic': 'cannot-turn-on',
        'if': ['cannot_turn_on', 'boots_after_action'],
        'question': 'A troubleshooting action led to a successful boot.',
        'cause': 'Problem resolved if boot is successful',
        'action': 'No further troubleshooting is required.',
        'resolved': True,
    },

    # PROBLEM 2: NO DISPLAY (ND1-ND12)
    {
        'id': 'ND1', 'topic': 'no-display',
        'if': ['no_display', 'computer_boots'],
        'question': 'The screen is blank while the computer appears to boot (lights or fans are on).',
        'cause': '',
        'action': 'Connect an external monitor.',
    },
    {
        'id': 'ND2', 'topic': 'no-display',
        'if': ['no_display', 'external_monitor_works'],
        'question': 'An external monitor displays an image properly.',
        'cause': 'Faulty laptop display or driver',
        'action': 'Update display driver.',
    },
    {
        'id': 'ND3', 'topic': 'no-display',
        'if': ['no_display', 'external_monitor_blank'],
        'question': 'The external monitor is also blank.',
        'cause': 'Graphics or system board problem',
        'action': 'Perform a hard reset.',
    },
    {
        'id': 'ND4', 'topic': 'no-display',
        'if': ['no_display'],
        'if_any': ['desktop', 'using_external_monitor'],
        'question': 'You are troubleshooting a desktop PC or using an external monitor.',
        'cause': '',
        'action': 'Check cable at both ends, swap cable, and select the correct input source.',
    },
    {
        'id': 'ND5', 'topic': 'no-display',
        'if': ['no_display', 'monitor_works_on_other_computer'],
        'question': 'The monitor works when connected to another computer.',
        'cause': 'Computer graphics side problem',
        'action': 'Inspect the computer graphics card/port and display drivers.',
    },
    {
        'id': 'ND6', 'topic': 'no-display',
        'if': ['no_display'],
        'if_any': ['desktop', 'using_external_monitor'],
        'if_not': ['monitor_works_on_other_computer'],
        'question': 'The monitor does NOT work on another computer (or has not been confirmed working).',
        'cause': '',
        'action': 'Run monitor self-test.',
    },
    {
        'id': 'ND7', 'topic': 'no-display',
        'if': ['no_display'],
        'question': 'There is still no display on the screen.',
        'cause': '',
        'action': 'Perform a hard reset.',
    },
    {
        'id': 'ND8', 'topic': 'no-display',
        'if': ['blank_screen', 'cannot_reach_os'],
        'question': 'The screen is blank and the computer cannot reach the operating system.',
        'cause': '',
        'action': 'Run hardware diagnostics.',
    },
    {
        'id': 'ND9', 'topic': 'no-display',
        'if': [],
        'if_any': ['stuck_at_logo', 'boot_device_not_found'],
        'question': 'The computer is stuck at the manufacturer logo or shows "Boot device not found".',
        'cause': 'Boot device not found or OS corruption',
        'action': 'Restart and check BIOS boot order.',
    },
    {
        'id': 'ND10', 'topic': 'no-display',
        'if': ['no_display', 'diagnostic_failed'],
        'question': 'Hardware diagnostics showed Failed.',
        'cause': '',
        'action': 'Contact support.',
    },
    {
        'id': 'ND11', 'topic': 'no-display',
        'if': ['hard_reset_tried', 'external_monitor_tried', 'ec_rtc_reset_tried', 'still_blank'],
        'question': 'Hard reset, external monitor, and EC/RTC reset were tried, and the screen is still blank.',
        'cause': '',
        'action': 'Contact support.',
    },
    {
        'id': 'ND12', 'topic': 'no-display',
        'if': ['boots_successfully', 'normal_display', 'temperature_normal'],
        'question': 'The computer boots successfully with a normal display and normal temperature.',
        'cause': 'Problem resolved',
        'action': 'The problem is resolved.',
        'resolved': True,
    },

    # PROBLEM 3: OVERHEATING (OH1-OH12)
    {
        'id': 'OH1', 'topic': 'overheating',
        'if': ['overheating', 'blocked_vents'],
        'question': 'The computer is overheating and air vents are blocked.',
        'cause': '',
        'action': 'Clear obstruction and clean vents.',
    },
    {
        'id': 'OH2', 'topic': 'overheating',
        'if': ['overheating', 'dust_accumulation'],
        'question': 'The computer is overheating and there is dust accumulation in the vents.',
        'cause': '',
        'action': 'Turn off, unplug, and clean vents with a can of compressed air.',
    },
    {
        'id': 'OH3', 'topic': 'overheating',
        'if': ['overheating', 'fan_not_spinning'],
        'question': 'The computer is overheating and the cooling fan is not spinning.',
        'cause': 'Faulty cooling fan',
        'action': 'Run fan diagnostic.',
    },
    {
        'id': 'OH4', 'topic': 'overheating',
        'if': ['fan_diagnostic_failed'],
        'question': 'The fan diagnostic test failed.',
        'cause': '',
        'action': 'Contact technical support.',
    },
    {
        'id': 'OH5', 'topic': 'overheating',
        'if': ['fan_unusually_loud'],
        'question': 'The cooling fan is unusually loud.',
        'cause': '',
        'action': 'Check vents and dust.',
    },
    {
        'id': 'OH6', 'topic': 'overheating',
        'if': ['overheating', 'light_use', 'vents_clean', 'fan_diagnostic_passed'],
        'question': 'Overheating happens during light use even though vents are clean and fan diagnostic passed.',
        'cause': 'Faulty heat sink or thermal material',
        'action': 'Contact support.',
    },
    {
        'id': 'OH7', 'topic': 'overheating',
        'if': ['overheating'],
        'if_any': ['unexpected_shutdown', 'performance_issues'],
        'question': 'Overheating occurs together with unexpected shutdowns or performance slowdowns.',
        'cause': '',
        'action': 'Update BIOS and drivers, set fan mode, and run fan diagnostic.',
    },
    {
        'id': 'OH8', 'topic': 'overheating',
        'if': ['overheating'],
        'if_any': ['on_soft_surface', 'room_above_35c'],
        'question': 'The laptop is on a soft surface (bed/pillow) or the room temperature is above 35°C.',
        'cause': '',
        'action': 'Move to a hard flat surface or a cooler room.',
    },
    {
        'id': 'OH9', 'topic': 'overheating',
        'if': ['unexpected_shutdown', 'computer_not_hot'],
        'question': 'The computer shuts down unexpectedly without feeling hot.',
        'cause': 'Possible battery or power problem',
        'action': 'Check adapter and run diagnostics.',
    },
    {
        'id': 'OH10', 'topic': 'overheating',
        'if': ['unexpected_shutdown', 'overheating_symptoms'],
        'question': 'The computer shuts down unexpectedly with signs of overheating.',
        'cause': 'Problem should be reclassified as Overheating',
        'action': 'Continue troubleshooting under the Overheating category.',
        'reclassify': 'overheating',
        'reclassify_slug': 'overheating',
    },
    {
        'id': 'OH11', 'topic': 'overheating',
        'if': ['overheating', 'vents_clean', 'temperature_normal'],
        'question': 'After cleaning the vents, the temperature has returned to normal.',
        'cause': 'Problem resolved',
        'action': 'The problem is resolved.',
        'resolved': True,
    },
    {
        'id': 'OH12', 'topic': 'overheating',
        'if': ['overheating_persists'],
        'question': 'Overheating still persists after cleaning and diagnostics.',
        'cause': '',
        'action': 'Contact technical support.',
    },
]

# Fact-based symptom checklists per category for true Forward Chaining web mode
CATEGORY_SYMPTOMS = {
    'cannot-turn-on': [
        ('indicator_off', 'Power indicator light is completely OFF'),
        ('indicator_on', 'Power indicator light is ON'),
        ('indicator_blinking', 'Power indicator light is blinking'),
        ('screen_blank', 'Screen remains completely blank/black (triggers No Display reclassification)'),
        ('connection_loose', 'Power cable or plug connection feels loose'),
        ('connection_fine', 'Power connection is plugged in securely'),
        ('cable_damaged', 'Power cable is frayed or physically damaged'),
        ('adapter_damaged', 'AC power adapter looks damaged or smells burnt'),
        ('basic_checks_failed', 'Already checked cable, outlet, and unplugged peripherals — still dead'),
        ('has_removable_battery', 'Laptop has a removable battery'),
        ('powers_on_without_battery', 'Laptop powers on when the removable battery is taken out'),
        ('battery_not_charged_long', 'Battery has not been charged for a long time'),
        ('desktop', 'This is a desktop PC'),
        ('psu_led_off', 'Desktop PSU BIST test LED stays OFF'),
        ('psu_led_on', 'Desktop PSU BIST test LED turns ON'),
        ('diagnostic_failed', 'Hardware diagnostic test showed Failed'),
        ('diagnostic_passed', 'Hardware diagnostic test passed, but still cannot turn on'),
        ('boots_after_action', 'Computer now boots successfully after trying an action'),
    ],
    'no-display': [
        ('computer_boots', 'Computer appears to boot (power lights or cooling fans turn on)'),
        ('desktop', 'This is a desktop PC'),
        ('using_external_monitor', 'Using or connected an external monitor'),
        ('external_monitor_works', 'External monitor displays a working image'),
        ('external_monitor_blank', 'External monitor is also blank'),
        ('monitor_works_on_other_computer', 'The monitor works when plugged into another computer'),
        ('blank_screen', 'Screen stays blank/black'),
        ('cannot_reach_os', 'Unable to reach Windows / operating system'),
        ('stuck_at_logo', 'Stuck at manufacturer logo during startup'),
        ('boot_device_not_found', 'Shows "Boot device not found" error'),
        ('diagnostic_failed', 'Hardware diagnostic test showed Failed'),
        ('hard_reset_tried', 'Already tried performing a hard reset'),
        ('external_monitor_tried', 'Already tested with an external monitor'),
        ('ec_rtc_reset_tried', 'Already tried EC / RTC reset'),
        ('still_blank', 'Screen is still blank after those resets'),
        ('boots_successfully', 'Computer now boots successfully'),
        ('normal_display', 'Display looks completely normal now'),
        ('temperature_normal', 'Operating temperature feels normal'),
    ],
    'overheating': [
        ('blocked_vents', 'Air vents are obstructed or blocked'),
        ('dust_accumulation', 'Visible dust buildup inside the air vents'),
        ('fan_not_spinning', 'Cooling fan is not spinning at all'),
        ('fan_unusually_loud', 'Cooling fan is unusually loud'),
        ('fan_diagnostic_failed', 'Fan diagnostic test failed'),
        ('fan_diagnostic_passed', 'Fan diagnostic test passed'),
        ('light_use', 'Overheating happens even during light use (browsing/idle)'),
        ('vents_clean', 'Air vents are clean and unobstructed'),
        ('unexpected_shutdown', 'Computer shuts down unexpectedly'),
        ('performance_issues', 'Noticeable lag, throttling, or performance drops'),
        ('on_soft_surface', 'Laptop is being used on a soft surface (bed, sofa, pillow)'),
        ('room_above_35c', 'Room temperature is above 35°C / very warm'),
        ('computer_not_hot', 'Computer shuts down unexpectedly without feeling hot'),
        ('overheating_symptoms', 'Shows clear signs of overheating before shutting down'),
        ('temperature_normal', 'Temperature returned to normal after cleaning vents'),
        ('overheating_persists', 'Overheating still persists after cleaning and diagnostics'),
    ],
}

CATEGORY_BASE_FACT = {
    'cannot-turn-on': 'cannot_turn_on',
    'no-display': 'no_display',
    'overheating': 'overheating',
}


def get_rules(overrides: dict = None) -> list:
    rules = copy.deepcopy(BASE_RULES)
    if overrides:
        for r in rules:
            ov = overrides.get(r['id'])
            if ov:
                r['question'] = ov['question']
                r['cause'] = ov['cause']
                r['action'] = ov['action']
    return rules


def load_facts(answers: dict) -> list:
    return [symptom for symptom, val in answers.items() if val is True]


def rule_matches(rule: dict, facts: list) -> bool:
    for condition in rule['if']:
        if condition not in facts:
            return False

    any_list = rule.get('if_any', [])
    if any_list:
        if not any(condition in facts for condition in any_list):
            return False

    for condition in rule.get('if_not', []):
        if condition in facts:
            return False

    return True


def rule_to_text(rule: dict) -> str:
    parts = list(rule['if'])
    if rule.get('if_any'):
        parts.append('(' + ' OR '.join(rule['if_any']) + ')')
    for condition in rule.get('if_not', []):
        parts.append('NOT ' + condition)

    then_parts = []
    if rule.get('cause'):
        then_parts.append('cause = ' + rule['cause'])
    if rule.get('action'):
        then_parts.append('action = ' + rule['action'])
    if rule.get('reclassify'):
        then_parts.append('reclassify problem = ' + rule['reclassify'])
    if rule.get('resolved'):
        then_parts.append('problem resolved')

    return 'IF ' + ' AND '.join(parts) + ' THEN ' + '; '.join(then_parts)


def run_forward_chaining(answers: dict, overrides: dict = None) -> dict:
    rules = get_rules(overrides)
    facts = load_facts(answers)
    fired_rules = []
    causes = []
    actions = []
    reclassified = []

    something_fired = True
    while something_fired:
        something_fired = False
        for rule in rules:
            if rule in fired_rules:
                continue
            if rule_matches(rule, facts):
                fired_rules.append(rule)
                something_fired = True

                if rule.get('cause') and rule['cause'] not in causes:
                    causes.append(rule['cause'])
                if rule.get('action') and rule['action'] not in actions:
                    actions.append(rule['action'])
                if rule.get('reclassify'):
                    new_problem = rule['reclassify']
                    if new_problem not in facts:
                        facts.append(new_problem)
                        reclassified.append(new_problem)
                if rule.get('resolved'):
                    if 'problem_resolved' not in facts:
                        facts.append('problem_resolved')

    fired_views = []
    for r in fired_rules:
        fired_views.append({
            'id': r['id'],
            'topic': r['topic'],
            'if_text': rule_to_text(r).split(' THEN ')[0].replace('IF ', '', 1),
            'full_text': rule_to_text(r),
            'cause': r.get('cause', ''),
            'action': r.get('action', ''),
            'reclassify_slug': r.get('reclassify_slug'),
            'resolved': bool(r.get('resolved')),
        })

    return {
        'facts': facts,
        'fired_rules': fired_views,
        'causes': causes,
        'actions': actions,
        'reclassified': reclassified,
        'resolved': 'problem_resolved' in facts,
    }
