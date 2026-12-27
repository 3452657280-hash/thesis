package com.legal.consult.controller;

import com.legal.consult.common.PageResult;
import com.legal.consult.common.Result;
import com.legal.consult.dto.PublicLawyerVO;
import com.legal.consult.qa.CategoryRules;
import com.legal.consult.entity.LawArticle;
import com.legal.consult.entity.Notice;
import com.legal.consult.service.PublicService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/public")
@RequiredArgsConstructor
public class PublicController {

    private final PublicService publicService;

    @GetMapping("/laws")
    public Result<PageResult<LawArticle>> laws(@RequestParam(required = false) String keyword,
                                               @RequestParam(required = false) String lawName,
                                               @RequestParam(required = false) String category,
                                               @RequestParam(required = false) Integer page,
                                               @RequestParam(required = false) Integer size) {
        return Result.ok(publicService.pageLaws(keyword, lawName, category, page, size));
    }

    @GetMapping("/categories")
    public Result<Map<String, String>> categories() {
        return Result.ok(CategoryRules.NAMES);
    }

    @GetMapping("/laws/names")
    public Result<List<String>> lawNames() {
        return Result.ok(publicService.lawNames());
    }


    @GetMapping("/notices")
    public Result<List<Notice>> notices() {
        return Result.ok(publicService.notices());
    }

    @GetMapping("/lawyers")
    public Result<PageResult<PublicLawyerVO>> lawyers(@RequestParam(required = false) String specialty,
                                                      @RequestParam(required = false) Integer page,
                                                      @RequestParam(required = false) Integer size) {
        return Result.ok(publicService.pageLawyers(specialty, page, size));
    }
}
