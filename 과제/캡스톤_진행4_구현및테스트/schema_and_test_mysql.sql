-- 헬스 운동 볼륨 기록·분석 시스템 — 6장 구현 및 테스트 (MySQL 8.0)
-- 빈 스키마에서 위에서부터 차례로 실행한다.


-- 6. 구현 및 테스트

-- (1) DB 생성 및 초기 데이터 삽입

-- 1) 사용자(user) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `user` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `username` VARCHAR(32) NOT NULL UNIQUE,
  `password_hash` VARCHAR(255) NOT NULL,
  `display_name` VARCHAR(50) NOT NULL,
  `height_cm` DECIMAL(4,1),
  `bio` VARCHAR(120),
  `share_with_friends` TINYINT(1) NOT NULL DEFAULT 1,
  `is_admin` TINYINT(1) NOT NULL DEFAULT 0,
  `created_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  CHECK (username REGEXP '^[A-Za-z0-9._-]{2,32}$'),
  CHECK (height_cm > 0),
  CHECK (share_with_friends IN (0, 1)),
  CHECK (is_admin IN (0, 1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `user` (id, username, password_hash, display_name, height_cm, bio, share_with_friends, is_admin, created_at) VALUES
  (1, 'admin', '$2b$12$EXAMPLE.HASH.NOT.A.REAL.PASSWORD.1', '배강민', NULL, NULL, 1, 1, '2026-09-08 13:39:49'),
  (2, 'reg1942', '$2b$12$EXAMPLE.HASH.NOT.A.REAL.PASSWORD.2', '강동훈', NULL, NULL, 1, 0, '2026-09-14 06:48:12');


-- 2) 근육_부위(muscle_group) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `muscle_group` (
  `id` INT NOT NULL,
  `code` VARCHAR(30) NOT NULL UNIQUE,
  `name_ko` VARCHAR(30) NOT NULL,
  `region` VARCHAR(4) NOT NULL,
  `level` VARCHAR(4) NOT NULL,
  `parent_id` INT,
  PRIMARY KEY (`id`),
  CHECK (region IN ('가슴', '등', '어깨', '팔', '하체', '코어')),
  CHECK (level IN ('근육', '세부')),
  CHECK (parent_id <> id),
  FOREIGN KEY (`parent_id`) REFERENCES `muscle_group` (`id`) ON DELETE RESTRICT,
  CHECK ((level = '근육' AND parent_id IS NULL) OR (level = '세부' AND parent_id IS NOT NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `muscle_group` (id, code, name_ko, region, level, parent_id) VALUES
  (1, 'chest', '가슴', '가슴', '근육', NULL),
  (2, 'back', '등', '등', '근육', NULL),
  (4, 'shoulders', '어깨', '어깨', '근육', NULL),
  (5, 'biceps', '이두', '팔', '근육', NULL),
  (6, 'triceps', '삼두', '팔', '근육', NULL),
  (7, 'forearms', '전완', '팔', '근육', NULL),
  (15, 'upper_chest', '상부 가슴', '가슴', '세부', 1),
  (16, 'mid_chest', '중부 가슴', '가슴', '세부', 1),
  (17, 'lower_chest', '하부 가슴', '가슴', '세부', 1),
  (19, 'lats', '광배근', '등', '세부', 2),
  (27, 'front_delt', '전면 삼각근', '어깨', '세부', 4),
  (29, 'rear_delt', '후면 삼각근', '어깨', '세부', 4);


-- 3) 종목(exercise) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `exercise` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `name_ko` VARCHAR(60) NOT NULL UNIQUE,
  `name_en` VARCHAR(60),
  `base_movement` VARCHAR(30),
  `bodyweight_factor` DECIMAL(3,2) NOT NULL DEFAULT 0,
  `load_multiplier` DECIMAL(3,2) NOT NULL DEFAULT 1,
  `is_builtin` TINYINT(1) NOT NULL,
  `default_target_id` INT NOT NULL,
  `owner_id` INT,
  PRIMARY KEY (`id`),
  CHECK (bodyweight_factor >= 0 AND bodyweight_factor <= 1),
  CHECK (load_multiplier > 0),
  CHECK (is_builtin IN (0, 1)),
  FOREIGN KEY (`default_target_id`) REFERENCES `muscle_group` (`id`) ON DELETE RESTRICT,
  FOREIGN KEY (`owner_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  CHECK ((is_builtin = 1 AND owner_id IS NULL) OR (is_builtin = 0 AND owner_id IS NOT NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `exercise` (id, name_ko, name_en, base_movement, bodyweight_factor, load_multiplier, is_builtin, default_target_id, owner_id) VALUES
  (1, '벤치프레스', 'Barbell Bench Press', '벤치프레스', 0, 1, 1, 16, NULL),
  (2, '인클라인 벤치프레스', 'Incline Barbell Bench Press', '벤치프레스', 0, 1, 1, 15, NULL),
  (3, '펙덱 플라이', 'Pec Deck Fly', '플라이', 0, 1, 1, 16, NULL),
  (4, '랫풀다운', 'Lat Pulldown', '풀다운', 0, 1, 1, 19, NULL),
  (5, '원암 덤벨 로우', 'One-arm Dumbbell Row', '로우', 0, 1, 1, 19, NULL),
  (6, '덤벨 컬', 'Dumbbell Curl', '컬', 0, 2, 1, 5, NULL),
  (7, '체스트 서포티드 티바 로우 머신', 'Chest-Supported T-Bar Row Machine', '로우', 0, 1, 1, 2, NULL),
  (8, '시티드 로우 머신', 'Seated Row Machine', '로우', 0, 1, 1, 2, NULL);

INSERT INTO `exercise` (id, name_ko, name_en, base_movement, bodyweight_factor, load_multiplier, is_builtin, default_target_id, owner_id) VALUES
  (9, '어시스티드 딥스', 'Assisted Dips', '딥스', 1, 1, 1, 17, NULL),
  (10, 'EZ바 컬', 'EZ-Bar Curl', '컬', 0, 1, 1, 5, NULL);


-- 4) 종목_변형태그(exercise_tag) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `exercise_tag` (
  `exercise_id` INT NOT NULL,
  `tag` VARCHAR(30) NOT NULL,
  PRIMARY KEY (`exercise_id`, `tag`),
  FOREIGN KEY (`exercise_id`) REFERENCES `exercise` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `exercise_tag` (exercise_id, tag) VALUES
  (1, '바벨'),
  (1, '플랫'),
  (2, '바벨'),
  (2, '인클라인'),
  (3, '머신'),
  (3, '시티드'),
  (4, '케이블'),
  (4, '시티드'),
  (4, '오버핸드'),
  (5, '덤벨'),
  (5, '싱글암'),
  (5, '편측'),
  (6, '덤벨'),
  (6, '스탠딩'),
  (7, '머신'),
  (7, '체스트서포티드'),
  (8, '머신'),
  (8, '시티드'),
  (8, '체스트서포티드'),
  (9, '머신');

INSERT INTO `exercise_tag` (exercise_id, tag) VALUES
  (9, '맨몸'),
  (10, 'EZ바'),
  (10, '스탠딩');


-- 5) 종목_별칭(exercise_alias) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `exercise_alias` (
  `exercise_id` INT NOT NULL,
  `alias` VARCHAR(60) NOT NULL,
  PRIMARY KEY (`exercise_id`, `alias`),
  FOREIGN KEY (`exercise_id`) REFERENCES `exercise` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `exercise_alias` (exercise_id, alias) VALUES
  (1, '바벨 벤치프레스'),
  (1, '플랫 벤치프레스'),
  (1, '벤치'),
  (2, '인클라인 바벨 벤치프레스'),
  (2, '인클라인 프레스'),
  (3, '펙덱'),
  (3, '펙 덱'),
  (3, '머신 플라이'),
  (4, '랫 풀다운'),
  (4, '렛풀다운'),
  (4, '와이드 그립 랫풀다운'),
  (5, '원암 로우'),
  (5, '덤벨 로우'),
  (5, '싱글암 덤벨 로우'),
  (6, '덤벨컬'),
  (6, '스탠딩 덤벨 컬'),
  (6, '얼터네이트 덤벨 컬'),
  (7, '티바 로우 머신'),
  (7, '체스트 서포티드 티바 로우'),
  (7, '티바 머신');

INSERT INTO `exercise_alias` (exercise_id, alias) VALUES
  (8, '로우 머신'),
  (8, '머신 로우'),
  (8, '시티드 로우머신'),
  (9, '어시스트 딥스'),
  (9, '딥스 어시스트 머신'),
  (9, '서포트 딥스'),
  (10, '이지바 컬'),
  (10, 'EZ 바 컬'),
  (10, '이지바컬');


-- 6) 머신(machine) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `machine` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `brand` VARCHAR(40) NOT NULL,
  `model` VARCHAR(80) NOT NULL,
  `name_ko` VARCHAR(80) NOT NULL,
  `source` VARCHAR(4) NOT NULL,
  `target_id` INT,
  PRIMARY KEY (`id`),
  UNIQUE (`brand`, `model`),
  CHECK (source IN ('시드', '사진', '직접')),
  FOREIGN KEY (`target_id`) REFERENCES `muscle_group` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `machine` (id, brand, model, name_ko, source, target_id) VALUES
  (1, 'Hammer Strength', 'MTS Iso-Lateral Row', '해머 MTS 로우', '시드', 2),
  (2, '뉴텍', 'Hammer Incline Bench Press (NT-03F)', '뉴텍 해머 인클라인 벤치 프레스', '시드', 15),
  (3, 'Life Fitness', 'Dual Adjustable Pulley with Stabilization', '라이프 듀얼 어저스터블 풀리 (스태빌라이제이션)', '시드', NULL);


-- 7) 헬스장(gym) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `gym` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `name` VARCHAR(80) NOT NULL,
  `address` VARCHAR(200),
  `latitude` DECIMAL(9,6),
  `longitude` DECIMAL(9,6),
  `place_id` VARCHAR(40) NOT NULL UNIQUE,
  PRIMARY KEY (`id`),
  CHECK (latitude >= -90 AND latitude <= 90),
  CHECK (longitude >= -180 AND longitude <= 180)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `gym` (id, name, address, latitude, longitude, place_id) VALUES
  (1, '스트롱 피트니스 천안점', '충청남도 천안시 동남구 (예시 주소)', 36.815100, 127.113900, 'sample-place-0001'),
  (2, '웨이트 팩토리 병천점', '충청남도 천안시 동남구 병천면 (예시 주소)', 36.762300, 127.298700, 'sample-place-0002');


-- 8) 운동_세션(workout_session) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `workout_session` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `date` DATE NOT NULL,
  `note` TEXT,
  `user_id` INT NOT NULL,
  PRIMARY KEY (`id`),
  FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `workout_session` (id, date, note, user_id) VALUES
  (1, '2026-11-11', NULL, 1),
  (2, '2026-11-20', NULL, 1),
  (3, '2026-12-06', NULL, 1),
  (4, '2026-09-14', NULL, 2);


-- 9) 세트(workout_set) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `workout_set` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `set_index` INT NOT NULL,
  `weight_kg` DECIMAL(6,2) NOT NULL,
  `reps` INT NOT NULL,
  `is_warmup` TINYINT(1) NOT NULL DEFAULT 0,
  `technique` VARCHAR(10),
  `client_id` CHAR(36) NOT NULL UNIQUE,
  `session_id` INT NOT NULL,
  `exercise_id` INT NOT NULL,
  `target_id` INT NOT NULL,
  `machine_id` INT,
  PRIMARY KEY (`id`),
  UNIQUE (`session_id`, `set_index`),
  CHECK (weight_kg >= 0 AND weight_kg <= 500 AND MOD(weight_kg * 4, 1) = 0),
  CHECK (reps >= 1 AND reps <= 100),
  CHECK (is_warmup IN (0, 1)),
  CHECK (technique IN ('드롭', '슈퍼세트', '컴파운드', '자이언트', '레스트포즈')),
  FOREIGN KEY (`session_id`) REFERENCES `workout_session` (`id`) ON DELETE CASCADE,
  FOREIGN KEY (`exercise_id`) REFERENCES `exercise` (`id`) ON DELETE RESTRICT,
  FOREIGN KEY (`target_id`) REFERENCES `muscle_group` (`id`) ON DELETE RESTRICT,
  FOREIGN KEY (`machine_id`) REFERENCES `machine` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `workout_set` (id, set_index, weight_kg, reps, is_warmup, technique, client_id, session_id, exercise_id, target_id, machine_id) VALUES
  (1, 1, 59, 12, 0, NULL, '12260cf1-3c28-4d8b-956b-d819ef141d3d', 1, 4, 19, NULL),
  (2, 2, 68, 12, 0, NULL, '7e9c42a0-c083-4460-a45b-056329de5b1c', 1, 4, 19, NULL),
  (3, 3, 10, 10, 0, NULL, '4f2906c8-06b0-4637-9a7f-61f0954bb745', 1, 7, 2, NULL),
  (4, 4, 30, 12, 0, NULL, '080bddb1-2258-4ba0-bce8-31574511ac82', 1, 7, 2, NULL),
  (5, 5, 20, 12, 0, NULL, '4a04d390-73a5-4eab-a656-e1f8d75f7a1f', 1, 8, 2, NULL),
  (6, 6, 20, 12, 0, NULL, '35d258e4-40a6-4621-9824-5e06f4dbe73e', 1, 8, 2, NULL),
  (7, 1, 30, 8, 0, NULL, 'ab587005-0c84-41b9-8c24-be4c65305619', 2, 9, 17, NULL),
  (8, 2, 30, 6, 0, NULL, 'eed6f645-e46e-477d-9139-566f167dbe12', 2, 9, 17, NULL);

INSERT INTO `workout_set` (id, set_index, weight_kg, reps, is_warmup, technique, client_id, session_id, exercise_id, target_id, machine_id) VALUES
  (9, 3, 20, 12, 0, NULL, '4ac0a97f-4911-441f-8ee6-6b1d85b1b22b', 2, 1, 16, NULL),
  (10, 4, 20, 10, 0, NULL, '904640ec-48d8-49fa-8021-bfe2ee035300', 2, 1, 16, NULL),
  (11, 5, 10, 10, 0, NULL, '2231c79a-2dc3-4786-b081-ad8ba684c4a8', 2, 7, 2, NULL),
  (12, 6, 10, 8, 0, NULL, '00bf6bb9-1550-489c-8d54-446117d21c5f', 2, 7, 2, NULL),
  (13, 1, 5, 10, 0, NULL, 'edbe8717-9178-43cf-8bcb-d405a7c07401', 3, 6, 5, NULL),
  (14, 2, 5, 10, 0, NULL, '6d19dd3d-ceb9-4fe6-bc4f-d7c5afc2605d', 3, 6, 5, NULL),
  (15, 3, 30, 6, 0, NULL, '20dc582c-71ee-4e08-95de-15ae62e9eacb', 3, 7, 2, NULL),
  (16, 4, 30, 6, 0, NULL, 'fe4d174d-9d1a-4297-9410-af62ffb91f12', 3, 7, 2, NULL);

INSERT INTO `workout_set` (id, set_index, weight_kg, reps, is_warmup, technique, client_id, session_id, exercise_id, target_id, machine_id) VALUES
  (17, 1, 40, 10, 0, NULL, '7b97f808-3e96-40e5-b307-c53d05ac864f', 4, 1, 16, NULL),
  (18, 2, 80, 10, 0, NULL, '34d994a9-8e12-4aff-a226-2f27183e301c', 4, 1, 16, NULL),
  (19, 3, 60, 10, 0, NULL, '14315674-54f7-40d2-b9d7-08fe13d4597e', 4, 2, 15, NULL),
  (20, 4, 60, 10, 0, NULL, 'f236481a-b75d-41f7-812d-a191eb521767', 4, 2, 15, NULL),
  (21, 5, 50, 10, 0, NULL, '3a7701e0-6fa7-43e9-b569-8279208daeba', 4, 3, 16, NULL),
  (22, 6, 50, 10, 0, NULL, '4ad5411a-5600-4771-b0cc-af61304801f9', 4, 3, 16, NULL);


-- 10) 신체_기록(body_record) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `body_record` (
  `user_id` INT NOT NULL,
  `date` DATE NOT NULL,
  `weight_kg` DECIMAL(5,2),
  `muscle_kg` DECIMAL(5,2),
  `fat_kg` DECIMAL(5,2),
  PRIMARY KEY (`user_id`, `date`),
  FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  CHECK (weight_kg > 0),
  CHECK (muscle_kg > 0),
  CHECK (fat_kg > 0),
  CHECK (weight_kg IS NOT NULL OR muscle_kg IS NOT NULL OR fat_kg IS NOT NULL)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `body_record` (user_id, date, weight_kg, muscle_kg, fat_kg) VALUES
  (1, '2026-07-21', 72, NULL, NULL);


-- 11) 보조근육(exercise_secondary_target) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `exercise_secondary_target` (
  `exercise_id` INT NOT NULL,
  `target_id` INT NOT NULL,
  PRIMARY KEY (`exercise_id`, `target_id`),
  FOREIGN KEY (`exercise_id`) REFERENCES `exercise` (`id`) ON DELETE CASCADE,
  FOREIGN KEY (`target_id`) REFERENCES `muscle_group` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `exercise_secondary_target` (exercise_id, target_id) VALUES
  (1, 6),
  (1, 27),
  (2, 6),
  (2, 27),
  (4, 5),
  (5, 5),
  (5, 29),
  (6, 7),
  (7, 5),
  (7, 29),
  (8, 5),
  (8, 29),
  (9, 6),
  (9, 27),
  (10, 7);


-- 12) 즐겨찾기(favorite) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `favorite` (
  `user_id` INT NOT NULL,
  `exercise_id` INT NOT NULL,
  `sort_order` INT NOT NULL,
  PRIMARY KEY (`user_id`, `exercise_id`),
  FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  FOREIGN KEY (`exercise_id`) REFERENCES `exercise` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `favorite` (user_id, exercise_id, sort_order) VALUES
  (1, 1, 0),
  (1, 4, 1),
  (1, 5, 2),
  (2, 2, 0),
  (2, 3, 1),
  (2, 10, 2);


-- 13) 내머신(user_machine) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `user_machine` (
  `user_id` INT NOT NULL,
  `machine_id` INT NOT NULL,
  `created_at` DATETIME NOT NULL,
  PRIMARY KEY (`user_id`, `machine_id`),
  FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  FOREIGN KEY (`machine_id`) REFERENCES `machine` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `user_machine` (user_id, machine_id, created_at) VALUES
  (1, 2, '2026-09-15 11:21:04'),
  (1, 1, '2026-11-11 09:47:16'),
  (1, 3, '2026-11-11 10:13:14');


-- 14) 헬스장머신(gym_machine) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `gym_machine` (
  `gym_id` INT NOT NULL,
  `machine_id` INT NOT NULL,
  `registered_by` INT,
  `registered_on` DATE NOT NULL,
  PRIMARY KEY (`gym_id`, `machine_id`),
  FOREIGN KEY (`gym_id`) REFERENCES `gym` (`id`) ON DELETE CASCADE,
  FOREIGN KEY (`machine_id`) REFERENCES `machine` (`id`) ON DELETE CASCADE,
  FOREIGN KEY (`registered_by`) REFERENCES `user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `gym_machine` (gym_id, machine_id, registered_by, registered_on) VALUES
  (1, 1, 1, '2026-11-11'),
  (1, 2, 1, '2026-11-11'),
  (1, 3, 1, '2026-11-11'),
  (2, 1, 2, '2026-09-14');


-- 15) 이용헬스장(user_gym) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `user_gym` (
  `user_id` INT NOT NULL,
  `gym_id` INT NOT NULL,
  `usage_type` VARCHAR(4) NOT NULL,
  `last_visit_on` DATE,
  PRIMARY KEY (`user_id`, `gym_id`),
  FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  FOREIGN KEY (`gym_id`) REFERENCES `gym` (`id`) ON DELETE CASCADE,
  CHECK (usage_type IN ('정기', '1일'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `user_gym` (user_id, gym_id, usage_type, last_visit_on) VALUES
  (1, 1, '정기', '2026-12-06'),
  (2, 1, '1일', '2026-09-14'),
  (1, 2, '1일', NULL);


-- 16) 친구관계(friendship) 테이블 생성 및 초기 데이터 삽입
CREATE TABLE `friendship` (
  `requester_id` INT NOT NULL,
  `addressee_id` INT NOT NULL,
  `status` VARCHAR(4) NOT NULL DEFAULT '요청',
  `created_at` DATETIME NOT NULL,
  `responded_at` DATETIME,
  `requester_share_level` VARCHAR(4) NOT NULL DEFAULT '일반',
  `addressee_share_level` VARCHAR(4) NOT NULL DEFAULT '일반',
  PRIMARY KEY (`requester_id`, `addressee_id`),
  FOREIGN KEY (`requester_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  CHECK (requester_id <> addressee_id),
  FOREIGN KEY (`addressee_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  CHECK (status IN ('요청', '수락')),
  CHECK (requester_share_level IN ('일반', '상세')),
  CHECK (addressee_share_level IN ('일반', '상세'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `friendship` (requester_id, addressee_id, status, created_at, responded_at, requester_share_level, addressee_share_level) VALUES
  (1, 2, '요청', '2026-09-15 11:00:39', NULL, '일반', '일반');


-- (2) 인덱스 및 시퀀스 생성

-- 1) 인덱스 생성
CREATE UNIQUE INDEX friendship_pair_uq ON `friendship` ((LEAST(requester_id, addressee_id)), (GREATEST(requester_id, addressee_id)));
CREATE INDEX session_user_date_idx ON `workout_session` (`user_id` ASC, `date` DESC);
CREATE INDEX set_ex_machine_idx ON `workout_set` (`exercise_id` ASC, `machine_id` ASC);
CREATE INDEX exercise_family_idx ON `exercise` (`base_movement` ASC);
CREATE INDEX exercise_target_idx ON `exercise` (`default_target_id` ASC);


-- 2) 시퀀스 생성
-- 다음에 부여할 세션ID를 직접 지정 (Oracle 시퀀스의 START WITH에 해당)
ALTER TABLE workout_session AUTO_INCREMENT = 5;


-- 3) 뷰 생성
CREATE VIEW set_volume AS
SELECT ws.id AS set_id, s.id AS session_id, s.user_id AS user_id, s.date AS date,
       ws.exercise_id AS exercise_id, ws.machine_id AS machine_id, ws.target_id AS target_id,
       ws.is_warmup AS is_warmup, ws.weight_kg AS weight_kg, ws.reps AS reps,
       (ws.weight_kg + e.bodyweight_factor * COALESCE(
            (SELECT br.weight_kg FROM body_record br
              WHERE br.user_id = s.user_id AND br.date <= s.date AND br.weight_kg IS NOT NULL
              ORDER BY br.date DESC LIMIT 1), 0)
       ) * e.load_multiplier * ws.reps AS volume_kg
  FROM workout_set ws
  JOIN workout_session s ON s.id = ws.session_id
  JOIN exercise e ON e.id = ws.exercise_id;

CREATE VIEW target_path AS
SELECT t.id AS id, t.code AS code, t.name_ko AS name_ko, t.region AS region, t.level AS level,
       COALESCE(p.id, t.id) AS muscle_id, COALESCE(p.name_ko, t.name_ko) AS muscle_name_ko
  FROM muscle_group t
  LEFT JOIN muscle_group p ON p.id = t.parent_id;


-- (3) DB 테스트용 SQL문

-- 1) 삽입 테스트용 SQL문
INSERT INTO workout_session (date, note, user_id)
VALUES ('2026-12-07', '등 운동', 1);

-- 방금 부여된 세션ID(LAST_INSERT_ID())로 그 세션의 세트를 삽입
INSERT INTO workout_set (set_index, weight_kg, reps, client_id, session_id, exercise_id, target_id)
VALUES (1, 60, 10, UUID(), LAST_INSERT_ID(), 4, 19);

SET @session_date = '2026-12-08', @note = '하체 운동', @user_id = 2;

INSERT INTO workout_session (date, note, user_id)
VALUES (@session_date, @note, @user_id);


-- 2) 삭제 테스트용 SQL문
DELETE FROM workout_session
WHERE  id = 5;

SET @session_id = 6;

DELETE FROM workout_session
WHERE  id = @session_id;


-- 3) 갱신 테스트용 SQL문
UPDATE workout_set
SET    reps = 10
WHERE  id = 1;

SET @weight_kg = 62.5;

UPDATE workout_set
SET    weight_kg = @weight_kg
WHERE  id = 1;


-- 4) 검색 테스트용 SQL문
SELECT s.date 운동일, e.name_ko 종목명, ws.weight_kg 중량, ws.reps 횟수
FROM   `user` u, workout_session s, workout_set ws, exercise e
WHERE  u.username = 'admin'
AND    ws.is_warmup = 0
AND    ws.weight_kg >= 40
AND    s.user_id = u.id
AND    ws.session_id = s.id
AND    ws.exercise_id = e.id
ORDER BY s.date, ws.set_index;

SET @username = 'admin';

SELECT tp.region 부위, tp.muscle_name_ko 근육, COUNT(*) 세트수, SUM(sv.volume_kg) 볼륨
FROM   set_volume sv, target_path tp, `user` u
WHERE  u.username = @username
AND    sv.is_warmup = 0
AND    sv.user_id = u.id
AND    sv.target_id = tp.id
GROUP BY tp.region, tp.muscle_name_ko
ORDER BY 볼륨 DESC;


-- (4) 테이블 및 시퀀스 삭제
DROP VIEW set_volume;
DROP VIEW target_path;
DROP TABLE `friendship`;
DROP TABLE `user_gym`;
DROP TABLE `gym_machine`;
DROP TABLE `user_machine`;
DROP TABLE `favorite`;
DROP TABLE `exercise_secondary_target`;
DROP TABLE `body_record`;
DROP TABLE `workout_set`;
DROP TABLE `workout_session`;
DROP TABLE `gym`;
DROP TABLE `machine`;
DROP TABLE `exercise_alias`;
DROP TABLE `exercise_tag`;
DROP TABLE `exercise`;
DROP TABLE `muscle_group`;
DROP TABLE `user`;

