"""
genetic_algorithm.py — Full Genetic Algorithm Scheduler for Timetable Pro.

Chromosome  = complete weekly timetable for one (year, section) pair.
Gene        = one time slot: {day, slot_index, subject_id, teacher_id, room_id, is_lab, is_lab_part2}
"""

import random
import copy

DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']
# slot_index 0-5; index 3 is the break (1:00-2:00) — treated as "no class"
SLOT_LABELS = ['9:00-10:00', '10:00-11:00', '11:00-12:00',
               '12:00-1:00', '1:00-2:00', '2:00-3:00', '3:00-4:00']
TEACHING_SLOTS = [0, 1, 2, 4, 5, 6]   # slot index 3 = lunch break, excluded

POP_SIZE    = 60
MAX_GENS    = 600
TOURNAMENT_SIZE = 5
MUTATION_RATE   = 0.05
ELITE_COUNT     = 2


# ---------------------------------------------------------------------------
# Gene helpers
# ---------------------------------------------------------------------------
def make_gene(day, slot_index, subject_id, teacher_id, room_id,
              is_lab=False, is_lab_part2=False):
    return {
        'day': day,
        'slot_index': slot_index,
        'subject_id': subject_id,
        'teacher_id': teacher_id,
        'room_id': room_id,
        'is_lab': is_lab,
        'is_lab_part2': is_lab_part2,
    }


def gene_key(gene):
    """(day, slot_index) tuple used as position identifier."""
    return (gene['day'], gene['slot_index'])


# ---------------------------------------------------------------------------
# Population initialisation
# ---------------------------------------------------------------------------
def _build_assignment_pool(assignments, num_teaching_slots):
    """
    Build a flat list of (subject_id, teacher_id, is_lab) tuples to fill the week.
    Respects hours_per_week; lab subjects occupy 2 consecutive slots counted as 2 hours.
    """
    pool = []
    for asgn in assignments:
        subj = asgn['subject']
        teacher_id = asgn['teacher_id']
        hours = asgn['hours_per_week']
        is_lab = subj['type'] == 'Lab'
        if is_lab:
            # Each lab session = 2 hours, so we add hours//2 lab pairs
            lab_sessions = max(1, hours // 2)
            for _ in range(lab_sessions):
                pool.append({'subject_id': subj['id'], 'teacher_id': teacher_id,
                             'is_lab': True})
        else:
            for _ in range(hours):
                pool.append({'subject_id': subj['id'], 'teacher_id': teacher_id,
                             'is_lab': False})
    # Trim or pad to fit available slots
    while len(pool) < num_teaching_slots:
        pool.append(None)   # free period
    while len(pool) > num_teaching_slots:
        pool.pop()
    return pool


def _available_room(rooms_by_type, is_lab):
    candidates = [r for r in rooms_by_type if r['is_lab'] == is_lab]
    if not candidates:
        candidates = rooms_by_type  # fallback
    return random.choice(candidates)['id'] if candidates else None


def _init_chromosome(assignments, rooms):
    """Create one random (but structurally valid) chromosome."""
    all_slots = [(d, s) for d in DAYS for s in TEACHING_SLOTS]
    num_slots = len(all_slots)  # 5 days * 6 slots = 30

    pool = _build_assignment_pool(assignments, num_slots)
    random.shuffle(pool)

    chromosome = []
    used_positions = set()
    lab_rooms = [r for r in rooms if r['is_lab']]
    lecture_rooms = [r for r in rooms if not r['is_lab']]
    all_rooms = rooms

    i = 0
    slot_idx = 0

    while slot_idx < len(all_slots):
        day, si = all_slots[slot_idx]
        if i >= len(pool):
            slot_idx += 1
            continue

        item = pool[i]
        i += 1

        if item is None:
            slot_idx += 1
            continue

        if item['is_lab']:
            # Need two consecutive teaching slots on the same day
            # Find next slot on same day
            if slot_idx + 1 < len(all_slots) and all_slots[slot_idx + 1][0] == day:
                next_si = all_slots[slot_idx + 1][1]
                # Ensure slots are actually consecutive (no gap)
                if next_si == si + 1:
                    room_id = (_available_room(lab_rooms, True)
                               if lab_rooms else _available_room(all_rooms, False))
                    chromosome.append(make_gene(day, si, item['subject_id'],
                                                item['teacher_id'], room_id,
                                                is_lab=True, is_lab_part2=False))
                    chromosome.append(make_gene(day, next_si, item['subject_id'],
                                                item['teacher_id'], room_id,
                                                is_lab=True, is_lab_part2=True))
                    slot_idx += 2
                    continue
            # Can't place lab pair here — place as single lecture fallback
            room_id = _available_room(lecture_rooms, False) if lecture_rooms else None
            chromosome.append(make_gene(day, si, item['subject_id'],
                                        item['teacher_id'], room_id,
                                        is_lab=False))
            slot_idx += 1
        else:
            room_id = _available_room(lecture_rooms, False) if lecture_rooms else None
            chromosome.append(make_gene(day, si, item['subject_id'],
                                        item['teacher_id'], room_id,
                                        is_lab=False))
            slot_idx += 1

    return chromosome


def init_population(assignments, rooms, size=POP_SIZE):
    return [_init_chromosome(assignments, rooms) for _ in range(size)]


# ---------------------------------------------------------------------------
# Fitness function
# ---------------------------------------------------------------------------
def compute_fitness(chromosome, all_chromosomes_same_gen=None):
    """
    Lower penalty = higher fitness.
    Returns (fitness_score, conflict_count).
    """
    teacher_slots = {}   # (teacher_id, day, slot_index) -> count
    room_slots    = {}   # (room_id,    day, slot_index) -> count
    section_slots = {}   # (day, slot_index)             -> count (per-section)
    lab_part1_positions = {}  # subject_id -> list of (day, slot_index)

    penalty = 0

    for gene in chromosome:
        day = gene['day']
        si  = gene['slot_index']
        tid = gene['teacher_id']
        rid = gene['room_id']
        is_lab_p2 = gene['is_lab_part2']
        is_lab    = gene['is_lab']

        # teacher conflict
        if tid:
            tk = (tid, day, si)
            teacher_slots[tk] = teacher_slots.get(tk, 0) + 1

        # room conflict
        if rid:
            rk = (rid, day, si)
            room_slots[rk] = room_slots.get(rk, 0) + 1

        # section conflict (same section shouldn't have 2 classes at same slot)
        sk = (day, si)
        section_slots[sk] = section_slots.get(sk, 0) + 1

        # track lab part1 positions for consecutive-check
        if is_lab and not is_lab_p2:
            sid = gene['subject_id']
            lab_part1_positions.setdefault(sid, []).append((day, si))

    # --- Hard: teacher double-booking ---
    for count in teacher_slots.values():
        if count > 1:
            penalty += 1000 * (count - 1)

    # --- Hard: room double-booking ---
    for count in room_slots.values():
        if count > 1:
            penalty += 1000 * (count - 1)

    # --- Hard: section double-booking ---
    for count in section_slots.values():
        if count > 1:
            penalty += 1000 * (count - 1)

    # --- Hard: lab sessions must be consecutive ---
    for gene in chromosome:
        if gene['is_lab'] and not gene['is_lab_part2']:
            day = gene['day']
            si  = gene['slot_index']
            # Look for its part2 gene
            found_part2 = any(
                g['is_lab'] and g['is_lab_part2'] and
                g['day'] == day and g['slot_index'] == si + 1 and
                g['subject_id'] == gene['subject_id']
                for g in chromosome
            )
            if not found_part2:
                penalty += 500

    # --- Soft: idle gaps per day ---
    by_day = {}
    for gene in chromosome:
        by_day.setdefault(gene['day'], []).append(gene['slot_index'])
    for day_slots in by_day.values():
        sorted_slots = sorted(set(day_slots))
        if len(sorted_slots) > 1:
            for a, b in zip(sorted_slots, sorted_slots[1:]):
                gap = b - a - 1
                if gap > 0:
                    penalty += 10 * gap

    # --- Soft: too many consecutive lectures (>3) ---
    for day_slots_list in by_day.values():
        sorted_slots = sorted(day_slots_list)
        run = 1
        for a, b in zip(sorted_slots, sorted_slots[1:]):
            if b == a + 1:
                run += 1
                if run > 3:
                    penalty += 5
            else:
                run = 1

    total_conflicts = sum(1 for c in teacher_slots.values() if c > 1) + \
                      sum(1 for c in room_slots.values()    if c > 1) + \
                      sum(1 for c in section_slots.values() if c > 1)

    fitness = 1.0 / (1.0 + penalty)
    return fitness, total_conflicts, penalty


# ---------------------------------------------------------------------------
# Selection (tournament)
# ---------------------------------------------------------------------------
def tournament_select(population, fitnesses, k=TOURNAMENT_SIZE):
    contestants = random.sample(range(len(population)), min(k, len(population)))
    best = max(contestants, key=lambda i: fitnesses[i][0])
    return copy.deepcopy(population[best])


# ---------------------------------------------------------------------------
# Crossover (day-boundary single-point)
# ---------------------------------------------------------------------------
def crossover(parent1, parent2):
    # Split at a random day boundary
    cut_day = random.choice(DAYS[1:])   # not the first day
    child1 = [g for g in parent1 if g['day'] < cut_day or g['day'] == cut_day] + \
             [g for g in parent2 if g['day'] > cut_day]
    child2 = [g for g in parent2 if g['day'] < cut_day or g['day'] == cut_day] + \
             [g for g in parent1 if g['day'] > cut_day]
    return child1, child2


# ---------------------------------------------------------------------------
# Mutation (swap two genes' slot assignments)
# ---------------------------------------------------------------------------
def mutate(chromosome, rate=MUTATION_RATE):
    chromosome = copy.deepcopy(chromosome)
    if len(chromosome) < 2:
        return chromosome
    for _ in range(max(1, int(len(chromosome) * rate))):
        i, j = random.sample(range(len(chromosome)), 2)
        # Swap positions (day, slot_index) between two genes
        chromosome[i]['day'],        chromosome[j]['day']        = \
            chromosome[j]['day'],        chromosome[i]['day']
        chromosome[i]['slot_index'], chromosome[j]['slot_index'] = \
            chromosome[j]['slot_index'], chromosome[i]['slot_index']
    return chromosome


# ---------------------------------------------------------------------------
# Main Evolution Loop
# ---------------------------------------------------------------------------
def evolve(assignments, rooms, max_gens=MAX_GENS, pop_size=POP_SIZE,
           progress_callback=None):
    """
    Run the GA.
    assignments: list of dicts with keys {teacher_id, hours_per_week, subject: {id, type, name}}
    rooms:       list of dicts {id, name, is_lab}
    Returns: (best_chromosome, best_fitness, conflict_count, generations_used)
    """
    if not assignments:
        return [], 0.0, 0, 0

    population = init_population(assignments, rooms, pop_size)

    best_chromosome = None
    best_fitness    = -1.0
    best_conflicts  = 999

    for gen in range(1, max_gens + 1):
        # Evaluate
        fitnesses = [compute_fitness(c) for c in population]

        # Track best
        for i, (fit, conflicts, penalty) in enumerate(fitnesses):
            if fit > best_fitness or (fit == best_fitness and conflicts < best_conflicts):
                best_fitness   = fit
                best_conflicts = conflicts
                best_chromosome = copy.deepcopy(population[i])

        if progress_callback:
            progress_callback(gen, best_fitness, best_conflicts)

        # Early stop: zero conflicts = perfect timetable
        if best_conflicts == 0:
            break

        # Sort by fitness descending
        ranked = sorted(range(len(population)), key=lambda i: fitnesses[i][0], reverse=True)

        # Elitism
        new_population = [copy.deepcopy(population[ranked[i]]) for i in range(ELITE_COUNT)]

        # Fill rest with crossover + mutation
        while len(new_population) < pop_size:
            p1 = tournament_select(population, fitnesses)
            p2 = tournament_select(population, fitnesses)
            c1, c2 = crossover(p1, p2)
            c1 = mutate(c1)
            c2 = mutate(c2)
            new_population.extend([c1, c2])

        population = new_population[:pop_size]

    return best_chromosome, best_fitness, best_conflicts, gen
