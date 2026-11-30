-- DataMind: негізгі сұраулар (db/schema.sql бойынша). Әр сұрау үстінде: қай прецедентке керек.

-- Прецедент: Жүйеге кіру (логинмен қолданушыны, компаниясы мен рөлін табу)  [JOIN]
SELECT u.id, u.full_name, r.code AS role, c.name AS company
FROM users u
JOIN roles r     ON r.id = u.role_id
JOIN companies c ON c.id = u.company_id
WHERE u.login = 'admin';

-- Прецедент: Соңғы шешімдерді көру (сұрақ, шешім, ниет)  [JOIN]
SELECT q.asked_at, q.text, d.decision, i.name_kk AS intent, d.confidence
FROM questions q
JOIN decisions d      ON d.question_id = q.id
LEFT JOIN intents i   ON i.id = d.intent_id
ORDER BY q.asked_at DESC
LIMIT 5;

-- Прецедент: Түсіндірме алу (шешімде қай ережелер іске қосылды)  [JOIN]
SELECT r.code, r.grp, r.action, r.description
FROM decision_rules dr
JOIN rules r ON r.id = dr.rule_id
WHERE dr.decision_id = 2;

-- Прецедент: Жүйе күйін қарау (шешім түрлері бойынша статистика)  [GROUP BY]
SELECT decision, COUNT(*) AS n, ROUND(AVG(latency_ms), 1) AS avg_latency_ms, ROUND(AVG(confidence), 3) AS avg_confidence
FROM decisions
GROUP BY decision
ORDER BY n DESC;

-- Прецедент: Кері байланыс беру (қанша қолданушы келіскен/келіспеген)  [GROUP BY]
SELECT d.decision, SUM(f.agree) AS agreed, COUNT(*) - SUM(f.agree) AS disagreed
FROM feedback f
JOIN decisions d ON d.id = f.decision_id
GROUP BY d.decision;

-- Прецедент: Қолданушы қосу (компанияға жаңа талдаушы қосу)  [INSERT]
INSERT INTO users (company_id, role_id, login, password_hash, full_name, created_at)
VALUES (2, 3, 'alatau_analyst', 'pbkdf2$200000$f6$aa11', 'Алатау талдаушысы', '2026-11-30');

-- Прецедент: Сұрақ қою (компаниялар бойынша белсенділік: кім қанша сұрақ қойды)  [JOIN + GROUP BY]
SELECT c.name AS company, COUNT(q.id) AS questions
FROM companies c
JOIN users u     ON u.company_id = c.id
JOIN questions q ON q.user_id = u.id
GROUP BY c.id
ORDER BY questions DESC;
