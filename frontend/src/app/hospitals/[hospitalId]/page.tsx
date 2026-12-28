"use client";

import { use, useState } from "react";
import { useHospital, useHospitalDepartments, useHospitalDoctors, useHospitalServices } from "@/hooks/use-queries";
import { Navbar } from "@/components/layout/navbar";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs } from "@/components/ui/tabs";
import { MapPin, Phone, Globe, Mail, Clock, CheckCircle2 } from "lucide-react";
import { EmergencyBanner } from "@/components/hospital/emergency-banner";
import { DepartmentCard } from "@/components/hospital/department-card";
import { ServiceCard } from "@/components/hospital/service-card";
import { FacilityList } from "@/components/hospital/facility-list";
import { DoctorCard } from "@/components/cards/DoctorCard";
import { StatusBadge } from "@/components/ui/badge";

export default function HospitalDetailPage({ params }: { params: Promise<{ hospitalId: string }> }) {
  const { hospitalId } = use(params);
  const { data: hospital, isLoading: isHospitalLoading } = useHospital(hospitalId);
  const { data: departments, isLoading: isDeptsLoading } = useHospitalDepartments(hospitalId);
  const { data: doctors, isLoading: isDocsLoading } = useHospitalDoctors(hospitalId);
  const { data: services, isLoading: isServicesLoading } = useHospitalServices(hospitalId);

  const [activeTab, setActiveTab] = useState("overview");

  if (isHospitalLoading) return <div className="min-h-screen bg-mist p-8"><Skeleton className="h-[400px] max-w-5xl mx-auto rounded-card" /></div>;
  if (!hospital) return <div className="p-8 text-center text-slate-500">Hospital not found.</div>;

  const tabs = [
    { key: "overview", label: "Overview" },
    { key: "departments", label: `Departments (${hospital.departmentCount || departments?.length || 0})` },
    { key: "doctors", label: `Doctors (${hospital.doctorCount || doctors?.length || 0})` },
    { key: "services", label: `Services (${hospital.serviceCount || services?.length || 0})` },
    { key: "facilities", label: "Facilities" },
  ];

  const isVerified = hospital.verification === "VERIFIED";

  return (
    <div className="min-h-screen bg-mist flex flex-col">
      <Navbar />
      <main className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 py-8">
        
        <div className="bg-white rounded-card shadow-sm border border-slate-200 overflow-hidden mb-8">
          <div className="p-6 sm:p-8">
            <div className="flex flex-col md:flex-row justify-between items-start gap-6 mb-6">
              <div>
                <div className="flex items-center gap-3 mb-2">
                  <h1 className="text-3xl font-bold text-navy-900">{hospital.name}</h1>
                  {isVerified && <StatusBadge status="Verified" tone="ok" />}
                  <StatusBadge status={hospital.type} tone="info" />
                </div>
                {hospital.address && (
                  <p className="flex items-center gap-2 text-slate-600 mt-2 text-lg">
                    <MapPin className="w-5 h-5 text-medical-500 shrink-0" />
                    {hospital.address}, {hospital.city}, {hospital.state} {hospital.postalCode}
                  </p>
                )}
              </div>
            </div>

            <EmergencyBanner 
              emergency={hospital.emergency} 
              ambulance={hospital.ambulanceAvailable} 
              phone={hospital.phone} 
            />

          </div>
          
          <Tabs tabs={tabs} active={activeTab} onChange={setActiveTab} className="px-6" />
        </div>

        <div className="mb-12">
          {activeTab === "overview" && (
            <div className="grid md:grid-cols-3 gap-8">
              <div className="md:col-span-2 space-y-8">
                <section>
                  <h2 className="text-xl font-semibold text-navy-900 mb-4">About {hospital.name}</h2>
                  <p className="text-slate-600 leading-relaxed">{hospital.description || "No description available."}</p>
                </section>
                
                {hospital.insurancePartners && hospital.insurancePartners.length > 0 && (
                  <section>
                    <h2 className="text-xl font-semibold text-navy-900 mb-4">Insurance Partners</h2>
                    <div className="flex flex-wrap gap-2">
                      {hospital.insurancePartners.map((ip, i) => (
                        <span key={i} className="px-3 py-1.5 bg-slate-100 text-slate-700 rounded-lg text-sm font-medium border border-slate-200">
                          {ip}
                        </span>
                      ))}
                    </div>
                  </section>
                )}
              </div>
              
              <div className="space-y-6">
                <div className="bg-white rounded-card p-6 border border-slate-200">
                  <h3 className="font-semibold text-navy-900 text-lg mb-4">Contact Info</h3>
                  <div className="space-y-4">
                    {hospital.phone && (
                      <div className="flex items-start gap-3">
                        <Phone className="w-5 h-5 text-slate-400 shrink-0" />
                        <div><p className="text-sm font-medium text-navy-900">Phone</p><a href={`tel:${hospital.phone}`} className="text-medical-600 hover:underline">{hospital.phone}</a></div>
                      </div>
                    )}
                    {hospital.email && (
                      <div className="flex items-start gap-3">
                        <Mail className="w-5 h-5 text-slate-400 shrink-0" />
                        <div><p className="text-sm font-medium text-navy-900">Email</p><a href={`mailto:${hospital.email}`} className="text-medical-600 hover:underline">{hospital.email}</a></div>
                      </div>
                    )}
                    {hospital.website && (
                      <div className="flex items-start gap-3">
                        <Globe className="w-5 h-5 text-slate-400 shrink-0" />
                        <div><p className="text-sm font-medium text-navy-900">Website</p><a href={hospital.website} target="_blank" rel="noopener noreferrer" className="text-medical-600 hover:underline break-all">{hospital.website}</a></div>
                      </div>
                    )}
                    {hospital.operatingHours && (
                      <div className="flex items-start gap-3">
                        <Clock className="w-5 h-5 text-slate-400 shrink-0" />
                        <div><p className="text-sm font-medium text-navy-900">Operating Hours</p><p className="text-slate-600">{hospital.operatingHours}</p></div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {activeTab === "departments" && (
            <div>
              {isDeptsLoading ? <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4"><Skeleton className="h-32" /><Skeleton className="h-32" /></div> : (
                <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-6">
                  {departments?.length ? departments.map(d => <DepartmentCard key={d.id} department={d} />) : <p className="text-slate-500">No departments found.</p>}
                </div>
              )}
            </div>
          )}

          {activeTab === "doctors" && (
            <div>
              {isDocsLoading ? <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4"><Skeleton className="h-48" /><Skeleton className="h-48" /></div> : (
                <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-6">
                  {doctors?.length ? doctors.map(d => <DoctorCard key={d.id} d={d} />) : <p className="text-slate-500">No doctors found.</p>}
                </div>
              )}
            </div>
          )}

          {activeTab === "services" && (
            <div>
              {isServicesLoading ? <div className="grid sm:grid-cols-2 gap-4"><Skeleton className="h-24" /><Skeleton className="h-24" /></div> : (
                <div className="grid sm:grid-cols-2 gap-6">
                  {services?.length ? services.map(s => <ServiceCard key={s.id} service={s} />) : <p className="text-slate-500">No services found.</p>}
                </div>
              )}
            </div>
          )}

          {activeTab === "facilities" && (
            <div className="bg-white rounded-card p-6 border border-slate-200">
              <FacilityList facilities={hospital.facilities || []} />
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
