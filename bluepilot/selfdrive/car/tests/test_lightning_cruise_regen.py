import unittest
from types import SimpleNamespace

from opendbc.car.ford.carcontroller import LongCtrlState, VisualAlert, lightning_regen_request
from opendbc.car.structs import CarControlSP
from openpilot.bluepilot.selfdrive.car.lightning_cruise_regen import SERVICES, add_cruise_regen_permission


class Inputs(dict):
  def __init__(self):
    self.valid = dict.fromkeys(SERVICES, True)
    self.logMonoTime = dict.fromkeys(SERVICES, 1_000_000_000)
    self["longitudinalPlan"] = SimpleNamespace(longitudinalPlanSource="cruise", shouldStop=False, fcw=False, hasLead=False)
    self["longitudinalPlanSP"] = SimpleNamespace(longitudinalPlanSource="cruise")
    self["radarState"] = SimpleNamespace(leadOne=SimpleNamespace(present=False), leadTwo=SimpleNamespace(present=False))


class TestLightningCruiseRegen(unittest.TestCase):
  def setUp(self):
    self.inputs = Inputs()
    self.cc_sp = CarControlSP()
    self.cc = SimpleNamespace(
      longActive=True, driverMonitoringEscalation=False,
      actuators=SimpleNamespace(accel=-0.3, longControlState=LongCtrlState.pid),
      cruiseControl=SimpleNamespace(cancel=False), hudControl=SimpleNamespace(visualAlert=VisualAlert.none),
    )
    self.cs = SimpleNamespace(out=SimpleNamespace(vEgo=40 / 2.23694, gasPressed=False, brakePressed=False))

  def permission(self):
    add_cruise_regen_permission(self.inputs, self.cc_sp, 1_080_000_000)

  def regen(self, accel=-0.3, pitch=0.0):
    return lightning_regen_request(self.cc, self.cc_sp, self.cs, accel, pitch)

  def test_cruise_on_any_grade_with_stock_floor(self):
    self.assertIsNone(self.regen())
    self.permission()
    self.assertEqual(self.regen(pitch=0.2), -0.3)
    self.assertEqual(self.regen(pitch=-0.15), -0.3)
    self.assertIsNone(self.regen(pitch=-0.25))
    self.cc_sp.params.append(CarControlSP.Param(key="disable_downhill_comp_UI", value=b"1"))
    self.assertEqual(self.regen(pitch=-0.25), -0.3)
    self.assertIsNone(self.regen(accel=-0.51))
    self.cc.actuators.accel = -0.51
    self.assertIsNone(self.regen())

  def test_handoff_reverts_for_driver_and_lead(self):
    self.permission()
    for target, field, value in (
      (self.cs.out, "vEgo", 15 / 2.23694),
      (self.cs.out, "brakePressed", True),
      (self.cs.out, "gasPressed", True),
      (self.cc, "longActive", False),
      (self.cc, "driverMonitoringEscalation", True),
      (self.cc.cruiseControl, "cancel", True),
      (self.cc.hudControl, "visualAlert", VisualAlert.fcw),
      (self.cc_sp.leadOne, "status", True),
      (self.cc_sp.leadTwo, "status", True),
    ):
      with self.subTest(field=field):
        old = getattr(target, field)
        setattr(target, field, value)
        self.assertIsNone(self.regen())
        setattr(target, field, old)

  def test_no_permission_for_noncruise_or_invalid_input(self):
    for service, field, value in (
      ("longitudinalPlan", "longitudinalPlanSource", "e2e"),
      ("longitudinalPlanSP", "longitudinalPlanSource", "sccMap"),
      ("longitudinalPlan", "shouldStop", True),
      ("longitudinalPlan", "fcw", True),
      ("longitudinalPlan", "hasLead", True),
    ):
      with self.subTest(service=service, field=field):
        old = getattr(self.inputs[service], field)
        setattr(self.inputs[service], field, value)
        self.permission()
        self.assertIsNone(self.regen())
        setattr(self.inputs[service], field, old)
    self.inputs["radarState"].leadTwo.present = True
    self.permission()
    self.assertIsNone(self.regen())
    self.inputs["radarState"].leadTwo.present = False
    self.inputs.valid["radarState"] = False
    self.permission()
    self.assertIsNone(self.regen())
    self.inputs.valid["radarState"] = True
    self.inputs.logMonoTime["longitudinalPlan"] -= 100_000_000
    self.permission()
    self.assertIsNone(self.regen())

  def test_existing_moving_lead_handoff(self):
    self.cs.out.vEgo = 52 / 2.23694
    self.cc_sp.leadOne.status = True
    self.cc_sp.leadOne.vLead = 48 / 2.23694
    self.cc_sp.leadOne.vRel = -4 / 2.23694
    self.cc_sp.leadOne.dRel = 50
    self.assertEqual(self.regen(), -0.3)
    self.assertIsNone(self.regen(pitch=-0.25))
