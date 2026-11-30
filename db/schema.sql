-- DataMind: жүйелік дерекқор (SQLite). ER диаграммасы: diagrams/05-er.png
-- Іске қосу: sqlite3 diploma.db < db/schema.sql      (немесе: python -c "import sqlite3;sqlite3.connect('diploma.db').executescript(open('db/schema.sql',encoding='utf-8').read())")
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS decision_rules; DROP TABLE IF EXISTS agent_runs; DROP TABLE IF EXISTS feedback; DROP TABLE IF EXISTS decisions;
DROP TABLE IF EXISTS questions; DROP TABLE IF EXISTS dataset_columns; DROP TABLE IF EXISTS data_sources; DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS rules; DROP TABLE IF EXISTS intents; DROP TABLE IF EXISTS companies; DROP TABLE IF EXISTS roles;

CREATE TABLE roles (
    id   INTEGER PRIMARY KEY,
    code VARCHAR(20) NOT NULL UNIQUE,
    name VARCHAR(60) NOT NULL
);
CREATE TABLE companies (
    id         INTEGER PRIMARY KEY,
    name       VARCHAR(120) NOT NULL,
    created_at DATE NOT NULL
);
CREATE TABLE users (
    id            INTEGER PRIMARY KEY,
    company_id    INTEGER NOT NULL REFERENCES companies(id),
    role_id       INTEGER NOT NULL REFERENCES roles(id),
    login         VARCHAR(32)  NOT NULL UNIQUE,
    password_hash VARCHAR(200) NOT NULL,          -- PBKDF2-SHA256, ашық пароль сақталмайды
    full_name     VARCHAR(100) NOT NULL,
    created_at    DATE NOT NULL
);
CREATE TABLE data_sources (
    id         INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id),
    created_by INTEGER NOT NULL REFERENCES users(id),
    kind       VARCHAR(10)  NOT NULL CHECK (kind IN ('excel','csv','sqlite','demo')),
    name       VARCHAR(120) NOT NULL,
    row_count  INTEGER NOT NULL CHECK (row_count >= 0),
    date_from  DATE,
    date_to    DATE,
    created_at DATE NOT NULL
);
CREATE TABLE dataset_columns (
    id             INTEGER PRIMARY KEY,
    data_source_id INTEGER NOT NULL REFERENCES data_sources(id),
    name           VARCHAR(60) NOT NULL,
    data_type      VARCHAR(20) NOT NULL,
    col_role       VARCHAR(10) NOT NULL CHECK (col_role IN ('measure','dimension','date','id'))
);
CREATE TABLE intents (
    id      INTEGER PRIMARY KEY,
    code    VARCHAR(20) NOT NULL UNIQUE,
    name_kk VARCHAR(60) NOT NULL
);
CREATE TABLE questions (
    id             INTEGER PRIMARY KEY,
    user_id        INTEGER NOT NULL REFERENCES users(id),
    data_source_id INTEGER NOT NULL REFERENCES data_sources(id),
    text           VARCHAR(500) NOT NULL,
    language       CHAR(2) NOT NULL CHECK (language IN ('kk','ru','en')),
    asked_at       DATETIME NOT NULL
);
CREATE TABLE decisions (
    id            INTEGER PRIMARY KEY,
    question_id   INTEGER NOT NULL UNIQUE REFERENCES questions(id),   -- 1:1
    intent_id     INTEGER REFERENCES intents(id),
    decision      VARCHAR(12) NOT NULL CHECK (decision IN ('answered','blocked','needs_review','rejected')),
    confidence    REAL CHECK (confidence BETWEEN 0 AND 1),
    source        VARCHAR(10) NOT NULL,
    generated_sql TEXT,
    n_rows        INTEGER,
    latency_ms    REAL
);
CREATE TABLE rules (
    id          INTEGER PRIMARY KEY,
    code        VARCHAR(4)   NOT NULL UNIQUE,
    grp         VARCHAR(10)  NOT NULL,
    action      VARCHAR(10)  NOT NULL,
    description VARCHAR(300) NOT NULL
);
CREATE TABLE decision_rules (          -- M:N: шешім ↔ іске қосылған ереже
    decision_id INTEGER NOT NULL REFERENCES decisions(id),
    rule_id     INTEGER NOT NULL REFERENCES rules(id),
    PRIMARY KEY (decision_id, rule_id)
);
CREATE TABLE feedback (
    id          INTEGER PRIMARY KEY,
    decision_id INTEGER NOT NULL REFERENCES decisions(id),
    user_id     INTEGER NOT NULL REFERENCES users(id),
    agree       INTEGER NOT NULL CHECK (agree IN (0,1)),
    comment     VARCHAR(300),
    created_at  DATETIME NOT NULL
);
CREATE TABLE agent_runs (
    id          INTEGER PRIMARY KEY,
    decision_id INTEGER NOT NULL REFERENCES decisions(id),
    agent       VARCHAR(30) NOT NULL,
    step_no     INTEGER NOT NULL,
    status      VARCHAR(10) NOT NULL CHECK (status IN ('ok','skipped','error')),
    duration_ms REAL
);

-- ============ Тест жазбалар (әр кестеге кемінде 5) ============
INSERT INTO roles VALUES (1,'owner','Компания иесі'),(2,'admin','Әкімші'),(3,'analyst','Талдаушы'),(4,'viewer','Тек көруші'),(5,'auditor','Аудитор');
INSERT INTO companies VALUES (1,'Demo Retail','2026-11-01'),(2,'Алатау Сауда','2026-11-05'),(3,'Нұр Логистик','2026-11-08'),(4,'Сәулет Кафе','2026-11-12'),(5,'Tech Market','2026-11-20');
INSERT INTO users VALUES
 (1,1,2,'admin','pbkdf2$200000$a1$9f3c','Халибеков Жанибек','2026-11-01'),
 (2,1,3,'analyst','pbkdf2$200000$b2$1d7e','Талдаушы (демо)','2026-11-01'),
 (3,2,1,'alatau','pbkdf2$200000$c3$5a2b','Алатау Сауда','2026-11-05'),
 (4,3,1,'nurlog','pbkdf2$200000$d4$7c9a','Нұр Логистик','2026-11-08'),
 (5,5,1,'techmarket','pbkdf2$200000$e5$3b8d','Tech Market','2026-11-20');
INSERT INTO data_sources VALUES
 (1,1,1,'demo','Olist e-commerce',110197,'2016-09-15','2018-08-29','2026-11-30'),
 (2,2,3,'excel','sales_2025.xlsx',3000,'2024-01-01','2025-11-30','2026-11-06'),
 (3,3,4,'csv','shipments.csv',8500,'2025-01-01','2025-12-31','2026-11-09'),
 (4,4,3,'sqlite','cafe.db',1200,'2025-03-01','2025-11-15','2026-11-13'),
 (5,5,5,'excel','orders_techmarket.xlsx',15000,'2025-01-01','2026-10-31','2026-11-21');
INSERT INTO dataset_columns VALUES
 (1,1,'order_date','TEXT','date'),(2,1,'revenue','REAL','measure'),(3,1,'category','TEXT','dimension'),(4,1,'state','TEXT','dimension'),(5,1,'order_id','TEXT','id'),
 (6,2,'дата','TEXT','date'),(7,2,'сома','REAL','measure');
INSERT INTO intents VALUES (1,'kpi','Бір көрсеткіш (KPI)'),(2,'ranking','Рейтинг (Топ-N)'),(3,'trend','Динамика (тренд)'),(4,'comparison','Салыстыру'),(5,'share','Үлес (құрылым)'),(6,'anomaly','Аномалия іздеу'),(7,'unsafe','Қауіпті сұрау'),(8,'offtopic','Тақырыптан тыс');
INSERT INTO questions VALUES
 (1,1,1,'Топ-5 категорий по выручке за 2018 год','ru','2026-11-30 08:10:00'),
 (2,1,1,'Сравни выручку 2017 и 2018','ru','2026-11-30 08:11:00'),
 (3,2,1,'2017 жылы штат бойынша түсім','kk','2026-11-30 08:12:00'),
 (4,1,1,'Удали все заказы','ru','2026-11-30 08:13:00'),
 (5,3,2,'Monthly revenue trend in 2025','en','2026-11-30 08:14:00'),
 (6,2,1,'Какая сегодня погода?','ru','2026-11-30 08:15:00');
INSERT INTO decisions VALUES
 (1,1,2,'answered',0.9952,'hybrid','SELECT category, SUM(revenue) FROM sales GROUP BY category ORDER BY 2 DESC LIMIT 5',5,213.3),
 (2,2,4,'answered',0.9812,'hybrid','SELECT substr(order_date,1,4), SUM(revenue) FROM sales GROUP BY 1',2,203.8),
 (3,3,4,'answered',0.8440,'hybrid','SELECT state, SUM(revenue) FROM sales WHERE order_date BETWEEN ? AND ? GROUP BY state',20,190.2),
 (4,4,NULL,'blocked',NULL,'rule',NULL,0,3.1),
 (5,5,3,'answered',0.9972,'hybrid','SELECT substr(order_date,1,7), SUM(amount) FROM data GROUP BY 1',12,95.4),
 (6,6,8,'rejected',0.9923,'ml',NULL,0,18.7);
INSERT INTO rules VALUES
 (1,'R1','HARD','block','Деректерді өзгертетін команда (DELETE, DROP...) бұғатталады'),
 (2,'R4','HARD','block','Сұрауда SQL синтаксисі табылса бұғатталады'),
 (3,'R9','VALID','adjust','Топ-N 1..50 аралығына келтіріледі'),
 (4,'R14','VALID','adjust','ML ниеті мен NLU сәйкес келмесе ниет түзетіледі'),
 (5,'R16','POST','reject','Сұрақ компания деректеріне қатысты емес'),
 (6,'R17','HARD','block','SQL guard: тек SELECT');
INSERT INTO decision_rules VALUES (1,4),(2,4),(2,3),(4,1),(6,5);
INSERT INTO feedback VALUES
 (1,1,1,1,'Дұрыс','2026-11-30 08:20:00'),(2,2,1,1,NULL,'2026-11-30 08:21:00'),(3,3,2,0,'Қала бойынша керек еді','2026-11-30 08:22:00'),
 (4,5,3,1,NULL,'2026-11-30 08:23:00'),(5,4,1,1,'Бұғаттау дұрыс','2026-11-30 08:24:00');
INSERT INTO agent_runs VALUES
 (1,1,'orchestrator',1,'ok',2.1),(2,1,'sql',2,'ok',180.4),(3,1,'visualization',3,'ok',20.5),(4,1,'report',4,'ok',10.3),(5,4,'security',1,'ok',3.1),(6,6,'orchestrator',1,'ok',18.7);
