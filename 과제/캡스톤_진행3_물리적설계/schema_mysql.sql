-- 헬스 운동 볼륨 기록·분석 시스템 — 내부 스키마 (MySQL 8.0)
-- content.py 에서 ddl.py 로 만든 파일이다. 직접 고치지 말고 content.py 를 고친 뒤 다시 만든다.
-- 참조되는 테이블이 먼저 오도록 순서를 맞췄다. 빈 스키마에서 실행한다.

-- 사용자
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

-- 근육_부위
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

-- 종목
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

-- 종목_변형태그
CREATE TABLE `exercise_tag` (
  `exercise_id` INT NOT NULL,
  `tag` VARCHAR(30) NOT NULL,
  PRIMARY KEY (`exercise_id`, `tag`),
  FOREIGN KEY (`exercise_id`) REFERENCES `exercise` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 종목_별칭
CREATE TABLE `exercise_alias` (
  `exercise_id` INT NOT NULL,
  `alias` VARCHAR(60) NOT NULL,
  PRIMARY KEY (`exercise_id`, `alias`),
  FOREIGN KEY (`exercise_id`) REFERENCES `exercise` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 머신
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

-- 헬스장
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

-- 운동_세션
CREATE TABLE `workout_session` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `date` DATE NOT NULL,
  `note` TEXT,
  `user_id` INT NOT NULL,
  PRIMARY KEY (`id`),
  FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 세트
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

-- 신체_기록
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

-- 보조근육
CREATE TABLE `exercise_secondary_target` (
  `exercise_id` INT NOT NULL,
  `target_id` INT NOT NULL,
  PRIMARY KEY (`exercise_id`, `target_id`),
  FOREIGN KEY (`exercise_id`) REFERENCES `exercise` (`id`) ON DELETE CASCADE,
  FOREIGN KEY (`target_id`) REFERENCES `muscle_group` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 즐겨찾기
CREATE TABLE `favorite` (
  `user_id` INT NOT NULL,
  `exercise_id` INT NOT NULL,
  `sort_order` INT NOT NULL,
  PRIMARY KEY (`user_id`, `exercise_id`),
  FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  FOREIGN KEY (`exercise_id`) REFERENCES `exercise` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 내머신
CREATE TABLE `user_machine` (
  `user_id` INT NOT NULL,
  `machine_id` INT NOT NULL,
  `created_at` DATETIME NOT NULL,
  PRIMARY KEY (`user_id`, `machine_id`),
  FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  FOREIGN KEY (`machine_id`) REFERENCES `machine` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 헬스장머신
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

-- 이용헬스장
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

-- 친구관계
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

CREATE UNIQUE INDEX friendship_pair_uq ON `friendship` ((LEAST(requester_id, addressee_id)), (GREATEST(requester_id, addressee_id)));

CREATE INDEX session_user_date_idx ON `workout_session` (`user_id` ASC, `date` DESC);
CREATE INDEX set_ex_machine_idx ON `workout_set` (`exercise_id` ASC, `machine_id` ASC);
CREATE INDEX exercise_family_idx ON `exercise` (`base_movement` ASC);
CREATE INDEX exercise_target_idx ON `exercise` (`default_target_id` ASC);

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
