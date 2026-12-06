-- France Energy Analytics
-- Generated physical data warehouse
CREATE DATABASE `france_energy_analytics`
CHARACTER SET utf8mb4
COLLATE utf8mb4_0900_bin;

USE `france_energy_analytics`;
SET SESSION time_zone = '+00:00';

CREATE TABLE `dim_calendrier` (
    `id_heure` INT NOT NULL,
    `date_heure_utc` DATETIME(3) NOT NULL,
    `date_heure_paris` VARCHAR(40) NOT NULL,
    `date_locale` DATE NOT NULL,
    `annee` INT NOT NULL,
    `trimestre` INT NOT NULL,
    `mois` INT NOT NULL,
    `jour` INT NOT NULL,
    `heure_locale` INT NOT NULL,
    `jour_semaine` INT NOT NULL,
    `semaine_iso` INT NOT NULL,
    `annee_iso` INT NOT NULL,
    `decalage_utc_minutes` INT NOT NULL,
    `heure_ete` BOOLEAN NOT NULL,
    `weekend` BOOLEAN NOT NULL,
    `saison` VARCHAR(16) NOT NULL,
    PRIMARY KEY (`id_heure`),
    KEY `ix_cal_date` (`date_heure_utc`)
) ENGINE=InnoDB ROW_FORMAT=DYNAMIC;

CREATE TABLE `dim_region` (
    `code_region` CHAR(2) NOT NULL,
    `region` VARCHAR(64) NOT NULL,
    `nombre_departements` INT NOT NULL,
    `perimetre` VARCHAR(64) NOT NULL,
    `present_ds02` BOOLEAN NOT NULL,
    `present_ds04` BOOLEAN NOT NULL,
    PRIMARY KEY (`code_region`)
) ENGINE=InnoDB ROW_FORMAT=DYNAMIC;

CREATE TABLE `dim_mode` (
    `id_mode` TINYINT UNSIGNED NOT NULL,
    `mode` VARCHAR(32) NOT NULL,
    `description` VARCHAR(255) NOT NULL,
    PRIMARY KEY (`id_mode`),
    UNIQUE KEY `uq_mode` (`mode`)
) ENGINE=InnoDB ROW_FORMAT=DYNAMIC;

CREATE TABLE `dim_population_nationale` (
    `annee` INT NOT NULL,
    `population_totale` BIGINT NOT NULL,
    `nombre_regions` INT NOT NULL,
    `statut_estimation` VARCHAR(32) NOT NULL,
    `date_reference` DATE NOT NULL,
    `perimetre` VARCHAR(64) NOT NULL,
    `source` VARCHAR(32) NOT NULL,
    `unite` VARCHAR(32) NOT NULL,
    `version_preparation` VARCHAR(128) NOT NULL,
    `evolution_annuelle_pct` DOUBLE NULL,
    PRIMARY KEY (`annee`)
) ENGINE=InnoDB ROW_FORMAT=DYNAMIC;

CREATE TABLE `dim_population_regionale` (
    `code_region` CHAR(2) NOT NULL,
    `region` VARCHAR(64) NOT NULL,
    `annee` INT NOT NULL,
    `date_reference` DATE NOT NULL,
    `population_totale` BIGINT NOT NULL,
    `statut_estimation` VARCHAR(32) NOT NULL,
    `feuille_source` VARCHAR(32) NOT NULL,
    `cellule_population` VARCHAR(32) NOT NULL,
    `source` VARCHAR(32) NOT NULL,
    `unite` VARCHAR(32) NOT NULL,
    `version_source` VARCHAR(32) NOT NULL,
    `annee_arrete_resultats` INT NOT NULL,
    `validation_documentaire` VARCHAR(32) NOT NULL,
    `version_politique_qualite` VARCHAR(128) NOT NULL,
    `cellule_statut_estimation` VARCHAR(32) NOT NULL,
    `region_source_insee` VARCHAR(64) NOT NULL,
    `statut_population_harmonise` VARCHAR(32) NOT NULL,
    `id_region_annee` VARCHAR(32) NOT NULL,
    `perimetre` VARCHAR(64) NOT NULL,
    `version_preparation` VARCHAR(128) NOT NULL,
    PRIMARY KEY (`code_region`, `annee`),
    CONSTRAINT `fk_01` FOREIGN KEY (`code_region`) REFERENCES `dim_region` (`code_region`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB ROW_FORMAT=DYNAMIC;

CREATE TABLE `dictionnaire_donnees` (
    `niveau` VARCHAR(32) NOT NULL,
    `mode` VARCHAR(32) NOT NULL,
    `variable` VARCHAR(128) NOT NULL,
    `origine` VARCHAR(128) NOT NULL,
    `type_pandas` VARCHAR(32) NOT NULL,
    `presents` INT NOT NULL,
    `absents` INT NOT NULL,
    `taux_presence_pct` DOUBLE NOT NULL,
    `non_additif_temps` BOOLEAN NOT NULL,
    PRIMARY KEY (`niveau`, `mode`, `variable`)
) ENGINE=InnoDB ROW_FORMAT=DYNAMIC;

CREATE TABLE `indicateurs_annuels` (
    `niveau` VARCHAR(32) NOT NULL,
    `mode` VARCHAR(32) NOT NULL,
    `indicateur` VARCHAR(64) NOT NULL,
    `annee` INT NOT NULL,
    `code_region` CHAR(2) NULL,
    `heures_attendues` INT NOT NULL,
    `heures_valides` INT NOT NULL,
    `energie_observee_mwh` DOUBLE NOT NULL,
    `population` BIGINT NOT NULL,
    `kwh_par_habitant_observes` DOUBLE NULL,
    `annee_complete` BOOLEAN NOT NULL,
    `id_indicateur` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `code_region_cle` CHAR(2) GENERATED ALWAYS AS (COALESCE(`code_region`, '00')) STORED,
    PRIMARY KEY (`id_indicateur`),
    UNIQUE KEY `uq_indicateur_metier` (`niveau`, `mode`, `indicateur`, `annee`, `code_region_cle`),
    CHECK (`code_region` IS NULL OR `code_region` <> '00')
) ENGINE=InnoDB ROW_FORMAT=DYNAMIC;

CREATE TABLE `reserves_methodologiques` (
    `id_reserve` VARCHAR(16) NOT NULL,
    `theme` VARCHAR(32) NOT NULL,
    `description` TEXT NOT NULL,
    PRIMARY KEY (`id_reserve`)
) ENGINE=InnoDB ROW_FORMAT=DYNAMIC;

CREATE TABLE `fait_energie_nationale` (
    `id_heure` INT NOT NULL,
    `date_heure_utc` DATETIME(3) NOT NULL,
    `annee` INT NOT NULL,
    `energie_consommation_mw` DOUBLE NULL,
    `energie_prevision_j_1_mw` DOUBLE NULL,
    `energie_prevision_j_mw` DOUBLE NULL,
    `energie_fioul_mw` DOUBLE NULL,
    `energie_charbon_mw` DOUBLE NULL,
    `energie_gaz_mw` DOUBLE NULL,
    `energie_nucleaire_mw` DOUBLE NULL,
    `energie_eolien_mw` DOUBLE NULL,
    `energie_solaire_mw` DOUBLE NULL,
    `energie_hydraulique_mw` DOUBLE NULL,
    `energie_pompage_mw` DOUBLE NULL,
    `energie_bioenergies_mw` DOUBLE NULL,
    `energie_ech_physiques_mw` DOUBLE NULL,
    `energie_taux_de_co2_g_kwh` DOUBLE NULL,
    `energie_ech_comm_angleterre_mw` DOUBLE NULL,
    `energie_ech_comm_espagne_mw` DOUBLE NULL,
    `energie_ech_comm_italie_mw` DOUBLE NULL,
    `energie_ech_comm_suisse_mw` DOUBLE NULL,
    `energie_ech_comm_allemagne_belgique_mw` DOUBLE NULL,
    `energie_fioul_tac_mw` DOUBLE NULL,
    `energie_fioul_cogeneration_mw` DOUBLE NULL,
    `energie_fioul_autres_mw` DOUBLE NULL,
    `energie_gaz_tac_mw` DOUBLE NULL,
    `energie_gaz_cogeneration_mw` DOUBLE NULL,
    `energie_gaz_ccg_mw` DOUBLE NULL,
    `energie_gaz_autres_mw` DOUBLE NULL,
    `energie_hydraulique_fil_de_l_eau_eclusee_mw` DOUBLE NULL,
    `energie_hydraulique_lacs_mw` DOUBLE NULL,
    `energie_hydraulique_step_turbinage_mw` DOUBLE NULL,
    `energie_bioenergies_dechets_mw` DOUBLE NULL,
    `energie_bioenergies_biomasse_mw` DOUBLE NULL,
    `energie_bioenergies_biogaz_mw` DOUBLE NULL,
    `energie_thermique_calcule_mw` DOUBLE NULL,
    `energie_production_totale_calculee_mw` DOUBLE NULL,
    `energie_production_renouvelable_calculee_mw` DOUBLE NULL,
    `energie_consommation_estimee_mwh` DOUBLE NULL,
    `energie_production_estimee_mwh` DOUBLE NULL,
    `energie_production_renouvelable_estimee_mwh` DOUBLE NULL,
    `energie_part_renouvelable_calculee` DOUBLE NULL,
    `meteo_t` DOUBLE NOT NULL,
    `meteo_tn` DOUBLE NOT NULL,
    `meteo_tx` DOUBLE NOT NULL,
    `meteo_rr1` DOUBLE NOT NULL,
    `meteo_ff` DOUBLE NOT NULL,
    `meteo_dd` DOUBLE NOT NULL,
    `meteo_glo` DOUBLE NULL,
    `meteo_ins` DOUBLE NULL,
    `meteo_u` DOUBLE NOT NULL,
    `meteo_td` DOUBLE NOT NULL,
    `meteo_fxi` DOUBLE NOT NULL,
    `meteo_fxy` DOUBLE NOT NULL,
    `meteo_pstat` DOUBLE NOT NULL,
    `meteo_pmer` DOUBLE NOT NULL,
    `meteo_n` DOUBLE NULL,
    `population_totale` BIGINT NOT NULL,
    `statut_population` VARCHAR(20) NOT NULL,
    `id_mode` TINYINT UNSIGNED NOT NULL,
    PRIMARY KEY (`id_mode`, `id_heure`),
    CONSTRAINT `fk_02` FOREIGN KEY (`id_heure`) REFERENCES `dim_calendrier` (`id_heure`) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT `fk_03` FOREIGN KEY (`id_mode`) REFERENCES `dim_mode` (`id_mode`) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT `fk_04` FOREIGN KEY (`annee`) REFERENCES `dim_population_nationale` (`annee`) ON DELETE RESTRICT ON UPDATE RESTRICT,
    KEY `ix_nat_date` (`date_heure_utc`),
    KEY `ix_nat_mode_annee` (`id_mode`, `annee`)
) ENGINE=InnoDB ROW_FORMAT=DYNAMIC;

CREATE TABLE `fait_energie_regionale` (
    `code_region` CHAR(2) NOT NULL,
    `id_heure` INT NOT NULL,
    `date_heure_utc` DATETIME(3) NOT NULL,
    `annee` INT NOT NULL,
    `energie_consommation_mw` DOUBLE NULL,
    `energie_thermique_mw` DOUBLE NULL,
    `energie_nucleaire_mw` DOUBLE NULL,
    `energie_eolien_mw` DOUBLE NULL,
    `energie_solaire_mw` DOUBLE NULL,
    `energie_hydraulique_mw` DOUBLE NULL,
    `energie_pompage_mw` DOUBLE NULL,
    `energie_bioenergies_mw` DOUBLE NULL,
    `energie_ech_physiques_mw` DOUBLE NULL,
    `energie_eolien_terrestre` DOUBLE NULL,
    `energie_eolien_offshore` DOUBLE NULL,
    `energie_tco_thermique` DOUBLE NULL,
    `energie_tco_nucleaire` DOUBLE NULL,
    `energie_tco_eolien` DOUBLE NULL,
    `energie_tco_solaire` DOUBLE NULL,
    `energie_tco_hydraulique` DOUBLE NULL,
    `energie_tco_bioenergies` DOUBLE NULL,
    `energie_tch_thermique` DOUBLE NULL,
    `energie_tch_nucleaire` DOUBLE NULL,
    `energie_tch_eolien` DOUBLE NULL,
    `energie_tch_solaire` DOUBLE NULL,
    `energie_tch_hydraulique` DOUBLE NULL,
    `energie_tch_bioenergies` DOUBLE NULL,
    `energie_production_totale_calculee_mw` DOUBLE NULL,
    `energie_production_renouvelable_calculee_mw` DOUBLE NULL,
    `energie_consommation_estimee_mwh` DOUBLE NULL,
    `energie_production_estimee_mwh` DOUBLE NULL,
    `energie_production_renouvelable_estimee_mwh` DOUBLE NULL,
    `energie_part_renouvelable_calculee` DOUBLE NULL,
    `meteo_t` DOUBLE NOT NULL,
    `meteo_tn` DOUBLE NOT NULL,
    `meteo_tx` DOUBLE NOT NULL,
    `meteo_rr1` DOUBLE NOT NULL,
    `meteo_ff` DOUBLE NOT NULL,
    `meteo_dd` DOUBLE NOT NULL,
    `meteo_glo` DOUBLE NULL,
    `meteo_ins` DOUBLE NULL,
    `meteo_u` DOUBLE NOT NULL,
    `meteo_td` DOUBLE NOT NULL,
    `meteo_fxi` DOUBLE NOT NULL,
    `meteo_fxy` DOUBLE NOT NULL,
    `meteo_pstat` DOUBLE NOT NULL,
    `meteo_pmer` DOUBLE NOT NULL,
    `meteo_n` DOUBLE NULL,
    `population_totale` BIGINT NOT NULL,
    `statut_population` VARCHAR(20) NOT NULL,
    `consommation_estimee_kwh_par_habitant` DOUBLE NULL,
    `production_estimee_kwh_par_habitant` DOUBLE NULL,
    `id_mode` TINYINT UNSIGNED NOT NULL,
    PRIMARY KEY (`id_mode`, `code_region`, `id_heure`),
    CONSTRAINT `fk_05` FOREIGN KEY (`id_heure`) REFERENCES `dim_calendrier` (`id_heure`) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT `fk_06` FOREIGN KEY (`id_mode`) REFERENCES `dim_mode` (`id_mode`) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT `fk_07` FOREIGN KEY (`code_region`) REFERENCES `dim_region` (`code_region`) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT `fk_08` FOREIGN KEY (`code_region`, `annee`) REFERENCES `dim_population_regionale` (`code_region`, `annee`) ON DELETE RESTRICT ON UPDATE RESTRICT,
    KEY `ix_reg_date` (`date_heure_utc`),
    KEY `ix_reg_mode_region_annee` (`id_mode`, `code_region`, `annee`)
) ENGINE=InnoDB ROW_FORMAT=DYNAMIC;

INSERT INTO `dim_mode` (`id_mode`, `mode`, `description`) VALUES
(1, 'principal', 'Mode analytique principal'),
(2, 'strict', 'Mode analytique strict');

CREATE VIEW `v_energie_nationale_principal` AS SELECT * FROM `fait_energie_nationale` WHERE `id_mode` = 1;
CREATE VIEW `v_energie_nationale_strict` AS SELECT * FROM `fait_energie_nationale` WHERE `id_mode` = 2;
CREATE VIEW `v_energie_regionale_principal` AS SELECT * FROM `fait_energie_regionale` WHERE `id_mode` = 1;
CREATE VIEW `v_energie_regionale_strict` AS SELECT * FROM `fait_energie_regionale` WHERE `id_mode` = 2;
