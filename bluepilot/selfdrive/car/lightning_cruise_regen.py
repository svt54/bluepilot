from opendbc.car.structs import CarControlSP

SERVICES = ("longitudinalPlan", "longitudinalPlanSP", "radarState")


def add_cruise_regen_permission(sm, control_sp: CarControlSP, now_nanos: int) -> None:
  # A default or old plan can still say cruise after the planner or radar has stopped publishing.
  for service in SERVICES:
    age = now_nanos - sm.logMonoTime[service]
    if not sm.valid[service] or not 0 <= age <= 150_000_000:
      return

  plan = sm["longitudinalPlan"]
  plan_sp = sm["longitudinalPlanSP"]
  radar = sm["radarState"]
  if (plan.longitudinalPlanSource == "cruise" and plan_sp.longitudinalPlanSource == "cruise" and
      not (plan.shouldStop or plan.fcw or plan.hasLead or radar.leadOne.present or radar.leadTwo.present)):
    control_sp.params.append(CarControlSP.Param(key="lightningCruiseRegenAllowed", value=b"1"))
