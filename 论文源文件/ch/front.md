[[ABSTRACT_ZH]]
普通人咨询法律问题时，往往用口语描述自己遇到的情况，与条文用语对不上，基于关键词的文本检索难以找准条文；大模型虽能直接作答，但所引依据是否存在、是否适用，用户难以核对。本文设计并实现了一个基于TF-IDF与朴素贝叶斯的法律咨询系统。首先获取六部法律的官方文本，按条切分为1706条，建成条文库；然后在jieba分词的基础上，自行实现了包括同义词扩展在内的文本预处理、多项式朴素贝叶斯分类和采用枢轴长度归一化的类内TF-IDF检索，先把问题分到劳动、消费等五类纠纷中的一类，再只在该类条文中检索；最后根据检索到的条文组装问题分析、法律依据、处理建议、风险提示四段式答复，所引条文都可以与原文逐条核对。系统采用Spring Boot、Vue3与FastAPI实现前后端分离的架构，支持咨询用户、律师和管理员三类角色，咨询记录可以转交律师。

在40题的测试集上，分类准确率为1.000，Top-3命中率、条号引用正确率和MRR分别为0.750、0.800和0.608，均高于不先分类的全库TF-IDF检索（0.575、0.625和0.461）；10道非法律问题全部拒答，算法处理单题的平均耗时为0.314毫秒，30个功能测试用例全部通过。大模型直接回答的条号引用正确率为0.900，高于本文方法，但本文方法引用的条文全部取自条文库、均可核查，不会出现条文库以外的引用，耗时与成本也低得多。
[[KEYWORDS_ZH]]
法律咨询；朴素贝叶斯；TF-IDF；文本检索；前后端分离
[[ABSTRACT_EN]]
Laypeople’s colloquial questions rarely match statutory wording, hampering keyword-based text retrieval, and citations in large language models’ direct answers are hard to verify. This thesis designs and implements a legal consultation system based on TF-IDF and naive Bayes. Official texts of six laws were split into a 1,706-article library. On top of jieba segmentation, preprocessing with synonym expansion, multinomial naive Bayes classification into five dispute types and within-category TF-IDF retrieval with pivoted length normalization were implemented from scratch. Retrieved articles underpin four-part answers (analysis, legal basis, advice, risk warning) with verifiable citations. Using front-end and back-end separation with Spring Boot, Vue3 and FastAPI, the system serves consulting users, lawyers and administrators, and consultation records can be forwarded to lawyers.

On 40 test questions, classification accuracy was 1.000; the Top-3 hit rate, article citation accuracy and MRR were 0.750, 0.800 and 0.608, versus 0.575, 0.625 and 0.461 for whole-library TF-IDF. All 10 non-legal questions were declined, the algorithm averaged 0.314 ms per question, and all 30 functional test cases passed. A large language model’s direct answers had higher article citation accuracy (0.900), but the proposed method cites only verifiable library articles and is far faster and cheaper.
[[KEYWORDS_EN]]
legal consultation; naive Bayes; TF-IDF; text retrieval; front-end and back-end separation
