import requests, json, time

base = 'http://127.0.0.1:5000'

# 1. Upload teacher CSV
print('1. Uploading teacher_load.csv...')
with open('data/teacher_load.csv', 'rb') as f:
    r = requests.post(base + '/upload-csv',
        data={'file_type': 'teacher'},
        files={'csv_file': ('teacher_load.csv', f, 'text/csv')},
        allow_redirects=False)
print('   Upload status:', r.status_code)

# 2. Check sections
print('2. Checking sections...')
r = requests.get(base + '/api/sections')
secs = r.json()
labels = [s['label'] for s in secs]
print('   Sections:', labels)

# 3. Add SE-A if no sections
if not secs:
    print('   Adding SE-A...')
    r = requests.post(base + '/api/sections',
        json={'year': 'SE', 'name': 'A', 'max_students': 60},
        headers={'Content-Type': 'application/json'})
    secs = [r.json()]

# 4. Generate for first section
if secs:
    sec = secs[0]
    lbl = sec['year'] + '-' + sec['section']
    print('3. Generating for', lbl, '(50 gens, pop=20)...')
    r = requests.post(base + '/api/generate',
        json={'year': sec['year'], 'section': sec['section'],
              'max_gens': 50, 'pop_size': 20},
        headers={'Content-Type': 'application/json'})
    run_key = r.json().get('run_key')
    print('   run_key:', run_key)

    for i in range(60):
        time.sleep(1)
        r2 = requests.get(base + '/api/generate/progress/' + run_key, stream=False)
        lines = [ln for ln in r2.text.split('\n') if ln.startswith('data:')]
        if lines:
            p = json.loads(lines[-1][5:])
            if i % 5 == 0 or p.get('done'):
                print('   gen=%s fitness=%s conflicts=%s done=%s' % (
                    p.get('gen','?'), p.get('fitness','?'),
                    p.get('conflicts','?'), p.get('done',False)))
            if p.get('done'):
                print('   Done!')
                break

    # 5. Get grid
    print('4. Fetching grid...')
    r = requests.get(base + '/api/timetable/' + sec['year'] + '/' + sec['section'])
    d = r.json()
    filled = sum(1 for day in d['grid'].values() for s in day.values() if s)
    print('   Filled slots:', filled)

    # 6. Validate
    print('5. Validating...')
    r = requests.get(base + '/api/validate/' + sec['year'] + '/' + sec['section'])
    v = r.json()
    print('   Conflict count:', v['conflict_count'])
    if v['conflicts']:
        for c in v['conflicts'][:3]:
            print('   -', c)
    else:
        print('   ZERO conflicts - timetable is valid!')

print('Test complete.')
