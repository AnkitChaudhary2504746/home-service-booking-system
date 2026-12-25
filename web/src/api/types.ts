/** Short names for the shapes in schema.ts, which is generated from the API (npm run types). */
import type { components } from "./schema";

type Schemas = components["schemas"];

export type Access = Schemas["Access"];
export type Admin = Schemas["AdminAccount"];
export type AdminToken = Schemas["AdminToken"];
export type Area = keyof Admin["role"]["permissions"];
export type AvailableProvider = Schemas["AvailableProvider"];
export type AvailableSlots = Schemas["AvailableSlots"];
export type Booking = Schemas["BookingAdmin"];
export type BookingConfirmation = Schemas["BookingConfirmation"];
export type BookingDetail = Schemas["BookingDetail"];
export type BookingEvent = Schemas["BookingEventAdmin"];
export type BookingStatus = Schemas["BookingStatus"];
export type BusinessSettings = Schemas["BusinessSettingsAdmin"];
export type Category = Schemas["CategoryAdmin"];
export type Customer = Schemas["CustomerAdmin"];
export type Email = Schemas["EmailAdmin"];
export type EmailDelivery = Schemas["EmailDelivery"];
export type EmailKind = Schemas["EmailKind"];
export type EmailStatus = Schemas["EmailStatus"];
export type EmailTemplate = Schemas["EmailTemplateAdmin"];
export type Provider = Schemas["ProviderAdmin"];
export type ProviderDay = Schemas["ProviderDay"];
export type Role = Schemas["RoleAdmin"];
export type Service = Schemas["ServiceAdmin"];
export type ServicePublic = Schemas["ServicePublic"];
export type TimeOff = Schemas["TimeOffListed"];
export type TimeOffCreated = Schemas["TimeOffCreated"];
export type Weekday = Schemas["Weekday"];
export type WeeklySchedule = Schemas["WeeklySchedule"];
export type WorkingPeriod = Schemas["WorkingPeriod"];

export type HandoverOutcome = Schemas["HandoverOutcome"];
export type JobHandover = Schemas["JobHandover"];

export type Page<Item> = { items: Item[]; total: number; limit: number; offset: number };
