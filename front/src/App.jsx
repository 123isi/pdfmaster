import React, { useState } from 'react';
import axios from 'axios';
import './App.css';

const HomePage = () => {
    const [pdfFile, setPdfFile] = useState(null);
    const [pdfStatus, setPdfStatus] = useState('');
    const [pdfLoading, setPdfLoading] = useState(false);

    const [url, setUrl] = useState('');
    const [urlTitle, setUrlTitle] = useState('');
    const [urlStatus, setUrlStatus] = useState('');
    const [urlLoading, setUrlLoading] = useState(false);

    const [query, setQuery] = useState('');
    const [answer, setAnswer] = useState('');
    const [sources, setSources] = useState([]);
    const [askLoading, setAskLoading] = useState(false);
    const [askError, setAskError] = useState('');

    const handlePdfChange = (e) => {
        setPdfFile(e.target.files?.[0] ?? null);
        setPdfStatus('');
    };

    const handleUploadPdf = async (e) => {
        e.preventDefault();
        if (!pdfFile) {
            setPdfStatus('업로드할 PDF 파일을 선택해 주세요.');
            return;
        }
        setPdfLoading(true);
        setPdfStatus('');
        try {
            const formData = new FormData();
            formData.append('file', pdfFile);
            const res = await axios.post(
                'http://127.0.0.1:8000/knowledge/upload/pdf',
                formData,
                {
                    headers: { 'Content-Type': 'multipart/form-data' },
                },
            );
            setPdfStatus(
                `"${res.data.title}" 문서를 추가했습니다. (청크 ${res.data.chunk_count}개)`,
            );
        } catch (err) {
            setPdfStatus('PDF 업로드 중 오류가 발생했습니다.');
        } finally {
            setPdfLoading(false);
        }
    };

    const handleUploadUrl = async (e) => {
        e.preventDefault();
        if (!url.trim()) {
            setUrlStatus('추가할 URL을 입력해 주세요.');
            return;
        }
        setUrlLoading(true);
        setUrlStatus('');
        try {
            const res = await axios.post(
                'http://127.0.0.1:8000/knowledge/upload/url',
                {
                    url: url.trim(),
                    title: urlTitle.trim() || null,
                },
            );
            setUrlStatus(
                `"${res.data.title}" 페이지를 추가했습니다. (청크 ${res.data.chunk_count}개)`,
            );
        } catch (err) {
            setUrlStatus('URL에서 텍스트를 가져오는 중 오류가 발생했습니다.');
        } finally {
            setUrlLoading(false);
        }
    };

    const handleAsk = async (e) => {
        e.preventDefault();
        if (!query.trim()) {
            setAskError('질문을 입력해 주세요.');
            return;
        }
        setAskLoading(true);
        setAskError('');
        setAnswer('');
        setSources([]);
        try {
            const res = await axios.post(
                'http://127.0.0.1:8000/knowledge/query',
                {
                    query: query.trim(),
                    top_k: 5,
                },
            );
            setAnswer(res.data.answer);
            setSources(res.data.sources || []);
        } catch (err) {
            if (
                err.response &&
                err.response.data &&
                err.response.data.detail
            ) {
                setAskError(err.response.data.detail);
            } else {
                setAskError('질문 처리 중 오류가 발생했습니다.');
            }
        } finally {
            setAskLoading(false);
        }
    };

    return (
        <>
            <header className="mobile-app-bar">
                <span className="mobile-app-title">PDF · 웹 지식 챗봇</span>
            </header>
            <main className="mobile-screen-body">
                <h2 className="home-title">개인 지식 공간</h2>
                <p className="home-subtitle">
                    PDF, 웹 페이지, 논문을 모아두고 나만의 AI 비서처럼 질문해 보세요.
                </p>

                <form className="rag-input-form" onSubmit={handleUploadPdf}>
                    <label className="auth-label">PDF 업로드</label>
                    <div className="rag-input-row">
                        <input
                            className="auth-input"
                            type="file"
                            accept=".pdf"
                            onChange={handlePdfChange}
                        />
                        <button
                            type="submit"
                            className="auth-button rag-analyze-button"
                            disabled={pdfLoading}
                        >
                            {pdfLoading ? '업로드 중...' : 'PDF 추가'}
                        </button>
                    </div>
                </form>
                {pdfStatus && <p className="rag-status-message">{pdfStatus}</p>}

                <section className="rag-section">
                    <h2 className="home-title">지식 챗봇에게 질문하기</h2>
                    <form className="rag-input-form" onSubmit={handleAsk}>
                        <textarea
                            className="auth-input"
                            rows={4}
                            placeholder="예) 이 논문의 주요 기여를 요약해줘, 또는 저장한 문서들 중에서 LLM 안전성 관련 내용을 알려줘"
                            value={query}
                            onChange={(e) => setQuery(e.target.value)}
                        />
                        <button
                            type="submit"
                            className="auth-button"
                            disabled={askLoading}
                        >
                            {askLoading ? '답변 생성 중...' : '질문하기'}
                        </button>
                    </form>
                    {askError && (
                        <p className="error-message">{askError}</p>
                    )}

                    {(answer || sources.length > 0) && (
                        <div className="rag-results">
                            {answer && (
                                <div className="rag-result-card">
                                    <h3 className="rag-result-title">
                                        답변
                                    </h3>
                                    <p className="rag-result-text">
                                        {answer}
                                    </p>
                                </div>
                            )}
                        </div>
                    )}
                </section>
            </main>
        </>
    );
};

function App() {

    return (
        <div className="app-shell">
            <div className="app-shell-inner">
                <header className="app-header">
                    <div className="app-logo">
                        <div className="app-logo-mark">C</div>
                        <div className="app-header-text">
                            <span className="app-logo-text">Call PDF RAG</span>
                            <span className="app-header-subtitle">
                                PDF · 웹 기반 개인 지식 챗봇
                            </span>
                        </div>
                    </div>
                </header>

                <main className="app-main app-main--mobile">
                    <div className="mobile-device">
                        <div className="mobile-notch" />
                        <div className="mobile-screen">
                            <HomePage />
                        </div>
                    </div>
                </main>
            </div>
        </div>
    );
}

export default App;
