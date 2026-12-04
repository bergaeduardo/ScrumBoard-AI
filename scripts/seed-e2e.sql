-- E2E test seed: board, sprint, and tickets for Playwright tests.
-- Runs in CI after alembic migrations and Better Auth migrations.
INSERT INTO boards (id, name) VALUES (1, 'E2E Test Board')
  ON CONFLICT (id) DO NOTHING;

INSERT INTO sprints (id, board_id, goal, status, starts_at, ends_at)
  VALUES (1, 1, 'E2E Sprint', 'active', CURRENT_DATE, CURRENT_DATE + 14)
  ON CONFLICT (id) DO NOTHING;

INSERT INTO tickets (id, sprint_id, type, title, status)
  VALUES
    ('E2E-001', 1, 'story', 'E2E test ticket alpha', 'todo'),
    ('E2E-002', 1, 'task',  'E2E test ticket beta',  'todo')
  ON CONFLICT (id) DO NOTHING;
