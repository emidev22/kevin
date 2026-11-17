"""Static category-to-model registry generated from canonical snapshots."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from compendium.models.category import CategoryModel

from compendium.models.generated.action_model import ActionModel
from compendium.models.generated.ammunition_model import AmmunitionModel
from compendium.models.generated.ancestry_model import AncestryModel
from compendium.models.generated.anchor_model import AnchorModel
from compendium.models.generated.animal_companion_advancement_model import AnimalCompanionAdvancementModel
from compendium.models.generated.animal_companion_specialization_model import AnimalCompanionSpecializationModel
from compendium.models.generated.archetype_model import ArchetypeModel
from compendium.models.generated.armor_group_model import ArmorGroupModel
from compendium.models.generated.armor_model import ArmorModel
from compendium.models.generated.background_model import BackgroundModel
from compendium.models.generated.category_page_model import CategoryPageModel
from compendium.models.generated.class_feature_model import ClassFeatureModel
from compendium.models.generated.class_model import ClassModel
from compendium.models.generated.companion_model import CompanionModel
from compendium.models.generated.computer_model import ComputerModel
from compendium.models.generated.condition_model import ConditionModel
from compendium.models.generated.connection_model import ConnectionModel
from compendium.models.generated.creature_ability_model import CreatureAbilityModel
from compendium.models.generated.creature_adjustment_model import CreatureAdjustmentModel
from compendium.models.generated.creature_family_model import CreatureFamilyModel
from compendium.models.generated.creature_model import CreatureModel
from compendium.models.generated.curse_model import CurseModel
from compendium.models.generated.deity_category_model import DeityCategoryModel
from compendium.models.generated.deity_model import DeityModel
from compendium.models.generated.disease_model import DiseaseModel
from compendium.models.generated.domain_model import DomainModel
from compendium.models.generated.equipment_model import EquipmentModel
from compendium.models.generated.exocortex_model import ExocortexModel
from compendium.models.generated.faction_model import FactionModel
from compendium.models.generated.familiar_ability_model import FamiliarAbilityModel
from compendium.models.generated.feat_model import FeatModel
from compendium.models.generated.fighting_style_model import FightingStyleModel
from compendium.models.generated.hazard_family_model import HazardFamilyModel
from compendium.models.generated.hazard_model import HazardModel
from compendium.models.generated.heritage_model import HeritageModel
from compendium.models.generated.item_bonus_model import ItemBonusModel
from compendium.models.generated.language_model import LanguageModel
from compendium.models.generated.leadership_style_model import LeadershipStyleModel
from compendium.models.generated.paradox_model import ParadoxModel
from compendium.models.generated.plane_model import PlaneModel
from compendium.models.generated.planet_model import PlanetModel
from compendium.models.generated.programming_language_model import ProgrammingLanguageModel
from compendium.models.generated.ritual_model import RitualModel
from compendium.models.generated.robot_customization_model import RobotCustomizationModel
from compendium.models.generated.rules_model import RulesModel
from compendium.models.generated.shield_model import ShieldModel
from compendium.models.generated.sidebar_model import SidebarModel
from compendium.models.generated.skill_general_action_model import SkillGeneralActionModel
from compendium.models.generated.skill_model import SkillModel
from compendium.models.generated.solar_manifestation_model import SolarManifestationModel
from compendium.models.generated.source_model import SourceModel
from compendium.models.generated.specialization_model import SpecializationModel
from compendium.models.generated.spell_model import SpellModel
from compendium.models.generated.starship_battle_station_model import StarshipBattleStationModel
from compendium.models.generated.starship_drone_model import StarshipDroneModel
from compendium.models.generated.starship_expansion_bay_model import StarshipExpansionBayModel
from compendium.models.generated.starship_frame_model import StarshipFrameModel
from compendium.models.generated.starship_scene_model import StarshipSceneModel
from compendium.models.generated.starship_weapon_model import StarshipWeaponModel
from compendium.models.generated.tradition_model import TraditionModel
from compendium.models.generated.trait_model import TraitModel
from compendium.models.generated.vehicle_model import VehicleModel
from compendium.models.generated.weapon_group_model import WeaponGroupModel
from compendium.models.generated.weapon_model import WeaponModel

CATEGORY_MODELS: dict[str, type[CategoryModel]] = {
    "action": ActionModel,
    "ammunition": AmmunitionModel,
    "ancestry": AncestryModel,
    "anchor": AnchorModel,
    "animal-companion-advancement": AnimalCompanionAdvancementModel,
    "animal-companion-specialization": AnimalCompanionSpecializationModel,
    "archetype": ArchetypeModel,
    "armor": ArmorModel,
    "armor-group": ArmorGroupModel,
    "background": BackgroundModel,
    "category-page": CategoryPageModel,
    "class": ClassModel,
    "class-feature": ClassFeatureModel,
    "companion": CompanionModel,
    "computer": ComputerModel,
    "condition": ConditionModel,
    "connection": ConnectionModel,
    "creature": CreatureModel,
    "creature-ability": CreatureAbilityModel,
    "creature-adjustment": CreatureAdjustmentModel,
    "creature-family": CreatureFamilyModel,
    "curse": CurseModel,
    "deity": DeityModel,
    "deity-category": DeityCategoryModel,
    "disease": DiseaseModel,
    "domain": DomainModel,
    "equipment": EquipmentModel,
    "exocortex": ExocortexModel,
    "faction": FactionModel,
    "familiar-ability": FamiliarAbilityModel,
    "feat": FeatModel,
    "fighting-style": FightingStyleModel,
    "hazard": HazardModel,
    "hazard-family": HazardFamilyModel,
    "heritage": HeritageModel,
    "item-bonus": ItemBonusModel,
    "language": LanguageModel,
    "leadership-style": LeadershipStyleModel,
    "paradox": ParadoxModel,
    "plane": PlaneModel,
    "planet": PlanetModel,
    "programming-language": ProgrammingLanguageModel,
    "ritual": RitualModel,
    "robot-customization": RobotCustomizationModel,
    "rules": RulesModel,
    "shield": ShieldModel,
    "sidebar": SidebarModel,
    "skill": SkillModel,
    "skill-general-action": SkillGeneralActionModel,
    "solar-manifestation": SolarManifestationModel,
    "source": SourceModel,
    "specialization": SpecializationModel,
    "spell": SpellModel,
    "starship-battle-station": StarshipBattleStationModel,
    "starship-drone": StarshipDroneModel,
    "starship-expansion-bay": StarshipExpansionBayModel,
    "starship-frame": StarshipFrameModel,
    "starship-scene": StarshipSceneModel,
    "starship-weapon": StarshipWeaponModel,
    "tradition": TraditionModel,
    "trait": TraitModel,
    "vehicle": VehicleModel,
    "weapon": WeaponModel,
    "weapon-group": WeaponGroupModel,
}
TABLE_MODELS: dict[str, type[CategoryModel]] = {model.__tablename__: model for model in CATEGORY_MODELS.values()}
