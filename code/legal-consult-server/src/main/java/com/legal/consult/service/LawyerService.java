package com.legal.consult.service;

import com.legal.consult.dto.LawyerRequests;
import com.legal.consult.entity.Appointment;
import com.legal.consult.entity.ConsultMessage;
import com.legal.consult.entity.LawyerProfile;

import java.util.List;

public interface LawyerService {

    LawyerProfile myProfile(Long uid);

    void saveProfile(Long uid, LawyerRequests.Profile req);

    List<Appointment> myReceivedAppointments(Long uid, Integer status);

    void handleAppointment(Long uid, Long appointmentId, LawyerRequests.HandleAppointment req);

    void createAppointment(Long uid, LawyerRequests.CreateAppointment req);

    List<Appointment> myAppointments(Long uid);

    /** 律师查看用户随预约转交的咨询记录（只能看转交给自己的）。 */
    List<ConsultMessage> transferredConsult(Long uid, Long appointmentId);
}
