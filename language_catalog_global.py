"""Local UI catalogs. Untranslated advanced strings fall back to English."""
import re

LANGUAGE_NAMES = {
    "fr": "Français", "es": "Español", "zh-CN": "简体中文",
    "ja": "日本語", "pt": "Português", "ar": "العربية",
}
CODES = tuple(LANGUAGE_NAMES)
CATALOGS = {code: {} for code in CODES}
ROWS = """
File|Fichier|Archivo|文件|ファイル|Arquivo|ملف
Edit|Édition|Editar|编辑|編集|Editar|تحرير
Pages|Pages|Páginas|页面|ページ|Páginas|الصفحات
Review|Révision|Revisar|审阅|レビュー|Revisão|مراجعة
Security|Sécurité|Seguridad|安全|セキュリティ|Segurança|الأمان
Help|Aide|Ayuda|帮助|ヘルプ|Ajuda|مساعدة
Language|Langue|Idioma|语言|言語|Idioma|اللغة
Home|Accueil|Inicio|主页|ホーム|Início|الرئيسية
Open PDF|Ouvrir un PDF|Abrir PDF|打开 PDF|PDF を開く|Abrir PDF|فتح PDF
PDF required|PDF requis|Se requiere un PDF|需要 PDF|PDF が必要です|PDF necessário|يلزم ملف PDF
Open a PDF first.|Ouvrez d’abord un PDF.|Abra primero un PDF.|请先打开 PDF。|先に PDF を開いてください。|Abra primeiro um PDF.|افتح ملف PDF أولاً.
Merge PDFs|Fusionner des PDF|Combinar PDF|合并 PDF|PDF を結合|Combinar PDFs|دمج ملفات PDF
Images to PDF|Images en PDF|Imágenes a PDF|图像转 PDF|画像から PDF|Imagens para PDF|صور إلى PDF
Create PDF from images|Créer un PDF à partir d’images|Crear PDF desde imágenes|从图像创建 PDF|画像から PDF を作成|Criar PDF a partir de imagens|إنشاء PDF من الصور
Save as / Export|Enregistrer sous / Exporter|Guardar como / Exportar|另存为 / 导出|名前を付けて保存 / 書き出し|Salvar como / Exportar|حفظ باسم / تصدير
Export|Exporter|Exportar|导出|書き出し|Exportar|تصدير
All formats|Tous les formats|Todos los formatos|所有格式|すべての形式|Todos os formatos|جميع التنسيقات
Print|Imprimer|Imprimir|打印|印刷|Imprimir|طباعة
Close current tab|Fermer l’onglet actif|Cerrar pestaña actual|关闭当前标签页|現在のタブを閉じる|Fechar aba atual|إغلاق علامة التبويب الحالية
Undo|Annuler|Deshacer|撤销|元に戻す|Desfazer|تراجع
Redo|Rétablir|Rehacer|重做|やり直す|Refazer|إعادة
Copy|Copier|Copiar|复制|コピー|Copiar|نسخ
Cut|Couper|Cortar|剪切|切り取り|Recortar|قص
Paste|Coller|Pegar|粘贴|貼り付け|Colar|لصق
Select all text on page|Sélectionner tout le texte de la page|Seleccionar todo el texto de la página|选择页面上的所有文本|ページ内の全テキストを選択|Selecionar todo o texto da página|تحديد كل نص الصفحة
Replace selected text|Remplacer le texte sélectionné|Reemplazar texto seleccionado|替换所选文本|選択したテキストを置換|Substituir texto selecionado|استبدال النص المحدد
Delete selected text|Supprimer le texte sélectionné|Eliminar texto seleccionado|删除所选文本|選択したテキストを削除|Excluir texto selecionado|حذف النص المحدد
Insert blank page|Insérer une page vierge|Insertar página en blanco|插入空白页|空白ページを挿入|Inserir página em branco|إدراج صفحة فارغة
Insert from another PDF|Insérer un autre PDF|Insertar desde otro PDF|从其他 PDF 插入|別の PDF から挿入|Inserir de outro PDF|إدراج من PDF آخر
Duplicate pages|Dupliquer des pages|Duplicar páginas|复制页面|ページを複製|Duplicar páginas|تكرار الصفحات
Move pages|Déplacer des pages|Mover páginas|移动页面|ページを移動|Mover páginas|نقل الصفحات
Rotate 90° clockwise|Tourner de 90° à droite|Girar 90° a la derecha|顺时针旋转 90°|右に90°回転|Girar 90° à direita|تدوير 90° إلى اليمين
Rotate 90° counterclockwise|Tourner de 90° à gauche|Girar 90° a la izquierda|逆时针旋转 90°|左に90°回転|Girar 90° à esquerda|تدوير 90° إلى اليسار
Rotate 180°|Tourner de 180°|Girar 180°|旋转 180°|180°回転|Girar 180°|تدوير 180°
Add page numbers|Ajouter des numéros de page|Añadir números de página|添加页码|ページ番号を追加|Adicionar números de página|إضافة أرقام الصفحات
Split PDF|Diviser un PDF|Dividir PDF|拆分 PDF|PDF を分割|Dividir PDF|تقسيم PDF
Delete pages|Supprimer des pages|Eliminar páginas|删除页面|ページを削除|Excluir páginas|حذف الصفحات
Annotations|Annotations|Anotaciones|批注|注釈|Anotações|التعليقات التوضيحية
Add sticky note|Ajouter une note|Añadir nota adhesiva|添加便笺|付箋を追加|Adicionar nota adesiva|إضافة ملاحظة
Add text box|Ajouter une zone de texte|Añadir cuadro de texto|添加文本框|テキストボックスを追加|Adicionar caixa de texto|إضافة مربع نص
Insert image|Insérer une image|Insertar imagen|插入图像|画像を挿入|Inserir imagem|إدراج صورة
Highlight|Surligner|Resaltar|高亮|ハイライト|Realçar|تمييز
Underline|Souligner|Subrayar|下划线|下線|Sublinhar|تسطير
Strike through|Barrer|Tachar|删除线|取り消し線|Tachar|يتوسطه خط
Document preflight|Contrôle du document|Comprobación del documento|文档预检|文書の事前チェック|Verificação do documento|فحص المستند
Document analysis|Analyse du document|Análisis del documento|文档分析|文書の分析|Análise do documento|تحليل المستند
Metadata|Métadonnées|Metadatos|元数据|メタデータ|Metadados|البيانات الوصفية
Encrypt|Chiffrer|Cifrar|加密|暗号化|Criptografar|تشفير
Optimize|Optimiser|Optimizar|优化|最適化|Otimizar|تحسين
Help center|Centre d’aide|Centro de ayuda|帮助中心|ヘルプセンター|Central de ajuda|مركز المساعدة
Keyboard shortcuts|Raccourcis clavier|Atajos de teclado|键盘快捷键|キーボードショートカット|Atalhos de teclado|اختصارات لوحة المفاتيح
Troubleshooting|Dépannage|Solución de problemas|故障排除|トラブルシューティング|Solução de problemas|استكشاف الأخطاء وإصلاحها
System information|Informations système|Información del sistema|系统信息|システム情報|Informações do sistema|معلومات النظام
About Quantoria|À propos de Quantoria|Acerca de Quantoria|关于 Quantoria|Quantoria について|Sobre o Quantoria|حول Quantoria
Previous page|Page précédente|Página anterior|上一页|前のページ|Página anterior|الصفحة السابقة
Next page|Page suivante|Página siguiente|下一页|次のページ|Próxima página|الصفحة التالية
Zoom out|Zoom arrière|Alejar|缩小|縮小|Reduzir|تصغير
Zoom in|Zoom avant|Acercar|放大|拡大|Ampliar|تكبير
Fit width|Ajuster à la largeur|Ajustar al ancho|适合宽度|幅に合わせる|Ajustar à largura|ملاءمة العرض
Page number|Numéro de page|Número de página|页码|ページ番号|Número da página|رقم الصفحة
Search PDF|Rechercher dans le PDF|Buscar en PDF|搜索 PDF|PDF 内を検索|Pesquisar no PDF|البحث في PDF
Find|Rechercher|Buscar|查找|検索|Pesquisar|بحث
Previous|Précédent|Anterior|上一个|前へ|Anterior|السابق
Next|Suivant|Siguiente|下一个|次へ|Próximo|التالي
Quick access|Accès rapide|Acceso rápido|快速访问|クイックアクセス|Acesso rápido|الوصول السريع
Workspaces|Espaces de travail|Espacios de trabajo|工作区|ワークスペース|Áreas de trabalho|مساحات العمل
Merge|Fusionner|Combinar|合并|結合|Combinar|دمج
Save As|Enregistrer sous|Guardar como|另存为|名前を付けて保存|Salvar como|حفظ باسم
Save as|Enregistrer sous|Guardar como|另存为|名前を付けて保存|Salvar como|حفظ باسم
Delete|Supprimer|Eliminar|删除|削除|Excluir|حذف
Duplicate|Dupliquer|Duplicar|复制|複製|Duplicar|تكرار
Move|Déplacer|Mover|移动|移動|Mover|نقل
Reorder|Réorganiser|Reordenar|重新排序|並べ替え|Reordenar|إعادة ترتيب
Rotate|Tourner|Girar|旋转|回転|Girar|تدوير
Watermark|Filigrane|Marca de agua|水印|透かし|Marca d’água|علامة مائية
Open tool|Ouvrir l’outil|Abrir herramienta|打开工具|ツールを開く|Abrir ferramenta|فتح الأداة
Tools|Outils|Herramientas|工具|ツール|Ferramentas|الأدوات
All tools|Tous les outils|Todas las herramientas|所有工具|すべてのツール|Todas as ferramentas|جميع الأدوات
Tool center|Centre d’outils|Centro de herramientas|工具中心|ツールセンター|Central de ferramentas|مركز الأدوات
Search tools…|Rechercher un outil…|Buscar herramientas…|搜索工具…|ツールを検索…|Pesquisar ferramentas…|البحث عن أدوات…
Favorites only|Favoris uniquement|Solo favoritos|仅收藏|お気に入りのみ|Apenas favoritos|المفضلة فقط
All|Tous|Todos|全部|すべて|Todos|الكل
Preferences|Préférences|Preferencias|首选项|環境設定|Preferências|التفضيلات
Documents|Documents|Documentos|文档|文書|Documentos|المستندات
General|Général|General|常规|一般|Geral|عام
View|Affichage|Vista|视图|表示|Exibir|عرض
Full screen|Plein écran|Pantalla completa|全屏|全画面|Tela cheia|ملء الشاشة
Full screen / Exit|Plein écran / Quitter|Pantalla completa / Salir|全屏 / 退出|全画面 / 終了|Tela cheia / Sair|ملء الشاشة / خروج
Read aloud|Lecture à voix haute|Leer en voz alta|朗读|読み上げ|Ler em voz alta|القراءة بصوت عالٍ
Pause / Resume|Pause / Reprendre|Pausar / Reanudar|暂停 / 继续|一時停止 / 再開|Pausar / Retomar|إيقاف مؤقت / استئناف
Stop|Arrêter|Detener|停止|停止|Parar|إيقاف
Recent files|Fichiers récents|Archivos recientes|最近使用的文件|最近使ったファイル|Arquivos recentes|الملفات الأخيرة
Forms and signatures|Formulaires et signatures|Formularios y firmas|表单和签名|フォームと署名|Formulários e assinaturas|النماذج والتوقيعات
Form Designer|Concepteur de formulaires|Diseñador de formularios|表单设计器|フォームデザイナー|Designer de Formulários|مصمم النماذج
Fill form|Remplir un formulaire|Rellenar formulario|填写表单|フォームに入力|Preencher formulário|تعبئة نموذج
Image signature|Signature visuelle|Firma con imagen|图像签名|画像署名|Assinatura em imagem|توقيع بصورة
Stamp|Tampon|Sello|图章|スタンプ|Carimbo|ختم
2D measurement|Mesure 2D|Medición 2D|二维测量|2D 測定|Medição 2D|قياس ثنائي الأبعاد
Scan and OCR|Numérisation et OCR|Escanear y OCR|扫描和 OCR|スキャンと OCR|Digitalização e OCR|المسح والتعرف الضوئي
Batch workflow|Traitement par lots|Flujo por lotes|批量工作流|一括ワークフロー|Fluxo em lote|سير العمل المجمع
Persistent PDF catalog|Catalogue PDF permanent|Catálogo PDF persistente|持久 PDF 索引|永続 PDF カタログ|Catálogo PDF persistente|فهرس PDF دائم
Certificates and digital signatures|Certificats et signatures numériques|Certificados y firmas digitales|证书和数字签名|証明書とデジタル署名|Certificados e assinaturas digitais|الشهادات والتوقيعات الرقمية
License and plans|Licence et offres|Licencia y planes|许可证和方案|ライセンスとプラン|Licença e planos|الترخيص والخطط
Free edition|Version gratuite|Versión gratuita|免费版|無料版|Versão gratuita|الإصدار المجاني
Close|Fermer|Cerrar|关闭|閉じる|Fechar|إغلاق
Cancel|Annuler|Cancelar|取消|キャンセル|Cancelar|إلغاء
OK|OK|Aceptar|确定|OK|OK|موافق
Yes|Oui|Sí|是|はい|Sim|نعم
No|Non|No|否|いいえ|Não|لا
Apply|Appliquer|Aplicar|应用|適用|Aplicar|تطبيق
Search|Rechercher|Buscar|搜索|検索|Pesquisar|بحث
Page|Page|Página|页|ページ|Página|صفحة
Text|Texte|Texto|文本|テキスト|Texto|نص
File name|Nom du fichier|Nombre del archivo|文件名|ファイル名|Nome do arquivo|اسم الملف
Password|Mot de passe|Contraseña|密码|パスワード|Senha|كلمة المرور
Output folder|Dossier de sortie|Carpeta de salida|输出文件夹|出力フォルダー|Pasta de saída|مجلد الإخراج
Browse|Parcourir|Examinar|浏览|参照|Procurar|استعراض
Select all|Tout sélectionner|Seleccionar todo|全选|すべて選択|Selecionar tudo|تحديد الكل
Clear|Effacer|Limpiar|清除|クリア|Limpar|مسح
Quality|Qualité|Calidad|质量|品質|Qualidade|الجودة
Resolution|Résolution|Resolución|分辨率|解像度|Resolução|الدقة
Create and edit|Créer et modifier|Crear y editar|创建和编辑|作成と編集|Criar e editar|إنشاء وتحرير
Review and share|Réviser et partager|Revisar y compartir|审阅和共享|レビューと共有|Revisar e compartilhar|مراجعة ومشاركة
Protect and inspect|Protéger et inspecter|Proteger e inspeccionar|保护和检查|保護と検査|Proteger e inspecionar|حماية وفحص
Customize and read|Personnaliser et lire|Personalizar y leer|自定义和阅读|カスタマイズと閲覧|Personalizar e ler|تخصيص وقراءة
Page {n}|Page {n}|Página {n}|第 {n} 页|ページ {n}|Página {n}|صفحة {n}
{n} tools|{n} outils|{n} herramientas|{n} 个工具|{n} 個のツール|{n} ferramentas|{n} أدوات
{n} topics|{n} rubriques|{n} temas|{n} 个主题|{n} 件のトピック|{n} tópicos|{n} مواضيع
General Studio|Studio général|Estudio general|综合工作室|一般スタジオ|Estúdio Geral|الاستوديو العام
Legal & Privacy|Juridique et confidentialité|Legal y privacidad|法律与隐私|法務・プライバシー|Jurídico e Privacidade|القانون والخصوصية
Academic & AI|Académique et IA|Académico e IA|学术与 AI|学術・AI|Acadêmico e IA|الأكاديمي والذكاء الاصطناعي
Technical & Forms|Technique et formulaires|Técnico y formularios|技术与表单|技術・フォーム|Técnico e Formulários|التقني والنماذج
Command Palette|Palette de commandes|Paleta de comandos|命令面板|コマンドパレット|Paleta de Comandos|لوحة الأوامر
1-Click Niche Playbooks|Workflows spécialisés en 1 clic|Flujos especializados en 1 clic|一键专业工作流|ワンクリック専門ワークフロー|Fluxos Especializados em 1 Clique|مسارات عمل بنقرة واحدة
Document Tools|Outils documentaires|Herramientas de documento|文档工具|文書ツール|Ferramentas de Documento|أدوات المستند
Recent Documents|Documents récents|Documentos recientes|最近文档|最近の文書|Documentos Recentes|المستندات الأخيرة
Drop a PDF file here|Déposez un fichier PDF ici|Suelte un archivo PDF aquí|将 PDF 文件拖放到此处|PDF ファイルをここにドロップ|Solte um arquivo PDF aqui|أسقط ملف PDF هنا
or click this area to choose a file|ou cliquez ici pour choisir un fichier|o haga clic aquí para elegir un archivo|或点击此处选择文件|またはここをクリックして選択|ou clique aqui para escolher um arquivo|أو انقر هنا لاختيار ملف
No recent documents yet.|Aucun document récent.|Aún no hay documentos recientes.|暂无最近文档。|最近の文書はありません。|Nenhum documento recente.|لا توجد مستندات حديثة بعد.
Create PDF from multiple formats|Créer un PDF multiformat|Crear PDF desde varios formatos|从多种格式创建 PDF|複数形式から PDF を作成|Criar PDF de vários formatos|إنشاء PDF من تنسيقات متعددة
Studio Panel|Panneau Studio|Panel de Estudio|工作室面板|スタジオパネル|Painel do Estúdio|لوحة الاستوديو
Summary & Risk|Résumé et risques|Resumen y riesgos|摘要与风险|要約・リスク|Resumo e Riscos|الملخص والمخاطر
AI Trace|Traces d’IA|Rastros de IA|AI 痕迹|AI 痕跡|Vestígios de IA|آثار الذكاء الاصطناعي
Document|Document|Documento|文档|文書|Documento|المستند
No open document|Aucun document ouvert|Ningún documento abierto|未打开文档|開いている文書はありません|Nenhum documento aberto|لا يوجد مستند مفتوح
Scan Summary & Risks|Analyser résumé et risques|Analizar resumen y riesgos|扫描摘要与风险|要約とリスクをスキャン|Analisar Resumo e Riscos|فحص الملخص والمخاطر
Scan AI Traces|Analyser les traces d’IA|Detectar rastros de IA|扫描 AI 痕迹|AI 痕跡をスキャン|Analisar Vestígios de IA|فحص آثار الذكاء الاصطناعي
Highlight Yellow|Surligner en jaune|Resaltar en amarillo|黄色高亮|黄色でハイライト|Realçar em Amarelo|تمييز بالأصفر
Highlight AI Traces Yellow|Surligner les traces d’IA en jaune|Resaltar rastros de IA en amarillo|将 AI 痕迹标黄|AI 痕跡を黄色でマーク|Realçar Vestígios de IA em Amarelo|تمييز آثار الذكاء الاصطناعي بالأصفر
Highlight Open Document Yellow|Surligner le document ouvert en jaune|Resaltar documento abierto en amarillo|标黄当前文档|開いている文書を黄色でマーク|Realçar Documento Aberto em Amarelo|تمييز المستند المفتوح بالأصفر
Save Yellow Highlighted Copy|Enregistrer la copie surlignée en jaune|Guardar copia resaltada en amarillo|保存标黄副本|黄色マーク済みコピーを保存|Salvar Cópia Realçada em Amarelo|حفظ نسخة مميزة بالأصفر
Note|Note|Nota|批注|メモ|Nota|ملاحظة
Translate|Traduire|Traducir|翻译|翻訳|Traduzir|ترجمة
Read|Lire|Leer|朗读|読み上げ|Ler|قراءة
Redact|Biffer|Censurar|密文涂黑|墨消し|Redigir|طمس دائم
Open Full AI Assistant|Ouvrir l’assistant IA complet|Abrir asistente IA completo|打开完整 AI 助手|完全版 AI アシスタントを開く|Abrir Assistente de IA Completo|فتح مساعد الذكاء الاصطناعي الكامل
Detailed AI Report|Rapport IA détaillé|Informe detallado de IA|详细 AI 报告|詳細 AI レポート|Relatório Detalhado de IA|تقرير الذكاء الاصطناعي المفصل
Compress to Target Size|Compresser à la taille cible|Comprimir al tamaño objetivo|压缩至目标大小|目標サイズへ圧縮|Comprimir para Tamanho Alvo|الضغط إلى الحجم المستهدف
Sanitize & Ship (Privacy)|Nettoyer et préparer (Confidentialité)|Limpiar y preparar (Privacidad)|隐私清理并准备共享|プライバシー保護して準備|Limpar e Preparar (Privacidade)|تنظيف وإعداد للمشاركة
Speech Studio|Studio vocal|Estudio de voz|语音工作室|音声スタジオ|Estúdio de Voz|استوديو الصوت
Play|Lire|Reproducir|播放|再生|Reproduzir|تشغيل
Pause|Pause|Pausar|暂停|一時停止|Pausar|إيقاف مؤقت
Resume|Reprendre|Reanudar|继续|再開|Retomar|استئناف
Prev|Préc.|Ant.|上一句|前へ|Ant.|السابق
Next sentence|Phrase suivante|Oración siguiente|下一句|次の文|Próxima frase|الجملة التالية
Previous sentence|Phrase précédente|Oración anterior|上一句|前の文|Frase anterior|الجملة السابقة
Audiobook (MP3/WAV)|Livre audio (MP3/WAV)|Audiolibro (MP3/WAV)|有声书 (MP3/WAV)|オーディオブック (MP3/WAV)|Audiolivro (MP3/WAV)|كتاب صوتي (MP3/WAV)
Create Audiobook|Créer un livre audio|Crear audiolibro|创建有声书|オーディオブックを作成|Criar Audiolivro|إنشاء كتاب صوتي
Audio Executive Briefing|Briefing audio de synthèse|Resumen ejecutivo en audio|音频执行简报|音声エグゼクティブブリーフィング|Resumo Executivo em Áudio|موجز تنفيذي صوتي
Listen Now|Écouter maintenant|Escuchar ahora|立即收听|今すぐ聴く|Ouvir Agora|استمع الآن
Save as Audio File|Enregistrer en fichier audio|Guardar como archivo de audio|保存为音频文件|音声ファイルとして保存|Salvar como Arquivo de Áudio|حفظ كملف صوتي
Refresh Briefing|Actualiser le briefing|Actualizar resumen|刷新简报|ブリーフィングを更新|Atualizar Resumo|تحديث الموجز
Summary Points|Points clés du résumé|Puntos del resumen|摘要要点|要約ポイント|Pontos do Resumo|نقاط الملخص
Include Risk Findings|Inclure les risques détectés|Incluir hallazgos de riesgo|包含风险发现|リスク検出を含める|Incluir Riscos Detectados|تضمين نتائج المخاطر
Export Engine|Moteur d’exportation|Motor de exportación|导出引擎|書き出しエンジン|Mecanismo de Exportação|محرك التصدير
Speech engine|Moteur vocal|Motor de voz|语音引擎|音声エンジン|Mecanismo de voz|محرك النطق
Local Windows TTS (Offline)|TTS Windows local (Hors ligne)|TTS local de Windows (Sin conexión)|本地 Windows 语音（离线）|ローカル Windows TTS（オフライン）|TTS Local do Windows (Offline)|نطق Windows المحلي (بدون إنترنت)
Microsoft Neural TTS (Online studio)|Microsoft Neural TTS (En ligne)|Microsoft Neural TTS (En línea)|微软神经语音（在线工作室）|Microsoft Neural TTS（オンライン）|Microsoft Neural TTS (Estúdio online)|Microsoft Neural TTS (متصل)
Fit to Target Size (Email / Portal)|Ajuster à la taille cible|Ajustar al tamaño objetivo|适配目标大小（邮件/门户）|目標サイズに合わせる|Ajustar ao Tamanho Alvo|الملاءمة مع الحجم المستهدف
Target Size|Taille cible|Tamaño objetivo|目标大小|目標サイズ|Tamanho Alvo|الحجم المستهدف
Target size reached|Taille cible atteinte|Tamaño objetivo alcanzado|已达到目标大小|目標サイズに到達|Tamanho alvo atingido|تم الوصول إلى الحجم المستهدف
Multi-PDF Case Room|Salle d’analyse multi-PDF|Sala de análisis multi-PDF|多 PDF 案例研究室|マルチ PDF ケースルーム|Sala de Análise Multi-PDF|غرفة تحليل ملفات PDF المتعددة
Add PDFs|Ajouter des PDF|Añadir archivos PDF|添加 PDF|PDF を追加|Adicionar PDFs|إضافة ملفات PDF
Add Open Tabs|Ajouter les onglets ouverts|Añadir pestañas abiertas|添加已打开标签页|開いているタブを追加|Adicionar Abas Abertas|إضافة التبويبات المفتوحة
Remove Selected|Supprimer la sélection|Eliminar selección|移除所选|選択を削除|Remover Selecionado|إزالة المحدد
Analyze Room|Analyser la salle|Analizar sala|分析全部文档|ルームを分析|Analisar Sala|تحليل الغرفة
Save Markdown Report|Enregistrer le rapport Markdown|Guardar informe Markdown|保存 Markdown 报告|Markdown レポートを保存|Salvar Relatório Markdown|حفظ تقرير Markdown
Comparison & Risk Matrix|Comparaison et matrice des risques|Comparación y matriz de riesgos|对比与风险矩阵|比較・リスクマトリックス|Comparação e Matriz de Riscos|المقارنة ومصفوفة المخاطر
Cross-Document Q&A|Questions-réponses inter-documents|Preguntas entre documentos|跨文档问答|文書横断 Q&A|Perguntas entre Documentos|أسئلة وأجوبة عبر المستندات
Ask|Demander|Preguntar|提问|質問する|Perguntar|اسأل
Shared Concepts|Concepts partagés|Conceptos compartidos|共同概念|共通キーワード|Conceitos Compartilhados|المفاهيم المشتركة
Divergences|Divergences|Divergencias|差异项|相違点|Divergências|الاختلافات
Bilingual PDF Translation|Traduction PDF bilingue|Traducción PDF bilingüe|双语 PDF 翻译|バイリンガル PDF 翻訳|Tradução de PDF Bilíngue|الترجمة ثنائية اللغة لملفات PDF
Layout Mode|Mode de mise en page|Modo de diseño|布局模式|レイアウトモード|Modo de Layout|وضع التخطيط
Source Language|Langue source|Idioma de origen|源语言|元の言語|Idioma de Origem|لغة المصدر
Target Language|Langue cible|Idioma de destino|目标语言|翻訳先言語|Idioma de Destino|اللغة الهدف
Translation Provider|Fournisseur de traduction|Proveedor de traducción|翻译引擎|翻訳プロバイダー|Provedor de Tradução|مزود الترجمة
Create Bilingual PDF|Créer un PDF bilingue|Crear PDF bilingue|生成双语 PDF|バイリンガル PDF を作成|Criar PDF Bilíngue|إنشاء ملف PDF ثنائي اللغة
Smart Table Extractor|Extracteur de tableaux intelligent|Extractor inteligente de tablas|智能表格提取器|スマート表抽出|Extrator Inteligente de Tabelas|مستخرج الجداول الذكي
Scan Tables|Analyser les tableaux|Escanear tablas|扫描表格|表をスキャン|Analisar Tabelas|فحص الجداول
Save Excel (.xlsx)|Enregistrer Excel (.xlsx)|Guardar Excel (.xlsx)|保存为 Excel (.xlsx)|Excel (.xlsx) を保存|Salvar Excel (.xlsx)|حفظ Excel (.xlsx)
Save CSV|Enregistrer CSV|Guardar CSV|保存为 CSV|CSV を保存|Salvar CSV|حفظ CSV
Save JSON|Enregistrer JSON|Guardar JSON|保存为 JSON|JSON を保存|Salvar JSON|حفظ JSON
Watch Folder Automation|Automatisation par dossier surveillé|Automatización de carpeta vigilada|监控文件夹自动化|監視フォルダー自動化|Automação de Pasta Monitorada|أتمتة المجلد المراقب
Folder Mapping|Mappage des dossiers|Asignación de carpetas|文件夹映射|フォルダー設定|Mapeamento de Pastas|تعيين المجلدات
Inbox Folder|Dossier d’entrée|Carpeta de entrada|输入文件夹|受信フォルダー|Pasta de Entrada|مجلد الوارد
Start Watching|Démarrer la surveillance|Iniciar vigilancia|开始监控|監視を開始|Iniciar Monitoramento|بدء المراقبة
Stop Watching|Arrêter la surveillance|Detener vigilancia|停止监控|監視を停止|Parar Monitoramento|إيقاف المراقبة
Scan Now|Analyser maintenant|Escanear ahora|立即扫描|今すぐスキャン|Analisar Agora|فحص الآن
Watch Interval|Intervalle d’analyse|Intervalo de vigilancia|扫描间隔|スキャン間隔|Intervalo de Verificação|فترة الفحص
Watermark Text|Texte du filigrane|Texto de marca de agua|水印文本|透かしテキスト|Texto da Marca d’água|نص العلامة المائية
Visual Page Organizer|Organiseur visuel de pages|Organizador visual de páginas|可视化页面管理器|ビジュアルページ整理|Organizador Visual de Páginas|منظم الصفحات المرئي
Compress PDF|Compresser le PDF|Comprimir PDF|压缩 PDF|PDF を圧縮|Comprimir PDF|ضغط PDF
AI Document Assistant|Assistant documentaire IA|Asistente de documentos IA|AI 文档助手|AI 文書アシスタント|Assistente de Documentos IA|مساعد المستندات بالذكاء الاصطناعي
AI Trace Check|Contrôle des traces d’IA|Comprobación de rastros de IA|AI 痕迹检测|AI 痕跡チェック|Verificação de Vestígios de IA|فحص آثار الذكاء الاصطناعي
Visual Compare|Comparaison visuelle|Comparación visual|视觉对比|ビジュアル比較|Comparação Visual|المقارنة البصرية
Preflight and PDF/A|Contrôle en amont et PDF/A|Preflight y PDF/A|预检与 PDF/A|プリフライトと PDF/A|Preflight e PDF/A|الفحص المسبق و PDF/A
Bates and Headers/Footers|Numérotation Bates et en-têtes|Bates y encabezados|Bates 编号与页眉页脚|ベイツ番号・ヘッダー|Numeração Bates e Cabeçalhos|ترقيم بيتس والرؤوس والتذييلات
Auto-Detect Forms|Détection auto des formulaires|Detección automática de formularios|自动识别表单|フォーム自動検出|Detecção Automática de Formulários|اكتشاف النماذج تلقائيًا
2D Area and Perimeter|Surface et périmètre 2D|Área y perímetro 2D|二维面积与周长|2D 面積・周囲長|Área e Perímetro 2D|قياس المساحة والمحيط ثنائي الأبعاد
Smart Block Editor|Éditeur de blocs intelligent|Editor inteligente de bloques|智能块编辑器|スマートブロック編集|Editor Inteligente de Blocos|محرر الكتل الذكي
Vector Shapes and Drawing|Formes vectorielles et dessin|Formas vectoriales y dibujo|矢量图形与绘图|ベクター図形と描画|Formas Vetoriais e Desenho|الأشكال المتجهة والرسم
Split View|Vue scindée|Vista dividida|分屏视图|分割表示|Visualização Dividida|عرض مقسم
Security and Permissions Center|Centre sécurité et autorisations|Centro de seguridad y permisos|安全与权限中心|セキュリティ・権限センター|Central de Segurança e Permissões|مركز الأمان والأذونات
Permanent Redaction|Biffure permanente|Censura permanente|永久密文涂黑|完全な墨消し|Redação Permanente|طمس دائم
Smart PII Redaction|Biffure PII intelligente|Censura inteligente de PII|智能隐私信息涂黑|スマート個人情報墨消し|Redação Inteligente de PII|طمس البيانات الشخصية الذكي
Bookmarks|Signets|Marcadores|书签|しおり|Marcadores|الإشارات المرجعية
Comments|Commentaires|Comentarios|评论|コメント|Comentários|التعليقات
Attachments|Pièces jointes|Adjuntos|附件|添付ファイル|Anexos|المرفقات
Ready|Prêt|Listo|就绪|準備完了|Pronto|جاهز
Completed|Terminé|Completado|已完成|完了|Concluído|مكتمل
Error|Erreur|Error|错误|エラー|Erro|خطأ
Save|Enregistrer|Guardar|保存|保存|Salvar|حفظ
Open|Ouvrir|Abrir|打开|開く|Abrir|فتح
Refresh|Actualiser|Actualizar|刷新|更新|Atualizar|تحديث
Start|Démarrer|Iniciar|开始|開始|Iniciar|بدء
Settings|Paramètres|Configuración|设置|設定|Configurações|الإعدادات
Profile|Profil|Perfil|配置文件|プロファイル|Perfil|الملف الشخصي
Risk Score|Score de risque|Puntuación de riesgo|风险评分|リスクスコア|Pontuação de Risco|درجة المخاطرة
Amount|Montant|Importe|金额|金額|Valor|المبلغ
Date|Date|Fecha|日期|日付|Data|التاريخ
Words|Mots|Palabras|字数|語数|Palavras|الكلمات
Points|Points|Puntos|要点|ポイント|Pontos|النقاط
Risks|Risques|Riesgos|风险|リスク|Riscos|المخاطر
Images|Images|Imágenes|图像|画像|Imagens|الصور
Fonts|Polices|Fuentes|字体|フォント|Fontes|الخطوط
Privacy|Confidentialité|Privacidad|隐私|プライバシー|Privacidade|الخصوصية
Audit Contract|Auditer le contrat|Auditar contrato|审查合同|契約を監査|Auditar Contrato|تدقيق العقد
Run Privacy Scan|Analyser la confidentialité|Escanear privacidad|执行隐私扫描|プライバシースキャン|Executar Verificação de Privacidade|فحص الخصوصية
Run Academic Check|Contrôle académique|Verificación académica|学术检查|学術チェック|Verificação Acadêmica|الفحص الأكاديمي
Check Deliverable|Vérifier le livrable|Verificar entregable|检查交付件|成果物をチェック|Verificar Entregável|فحص حزمة التسليم
Choose PDF|Choisir un PDF|Elegir PDF|选择 PDF|PDF を選択|Escolher PDF|اختر ملف PDF
Run Analysis|Lancer l’analyse|Ejecutar análisis|运行分析|分析を実行|Executar Análise|تشغيل التحليل
Recommended Next Steps|Étapes suivantes recommandées|Siguientes pasos recomendados|建议后续步骤|推奨される次のステップ|Próximos Passos Recomendados|الخطوات التالية الموصى بها
Save Report|Enregistrer le rapport|Guardar informe|保存报告|レポートを保存|Salvar Relatório|حفظ التقرير
Dark mode|Mode sombre|Modo oscuro|深色模式|ダークモード|Modo escuro|الوضع الداكن
Light mode|Mode clair|Modo claro|浅色模式|ライトモード|Modo claro|الوضع الفاتح
Reading|Lecture|Lectura|阅读|読書|Leitura|القراءة
Editing|Édition|Edición|编辑|編集|Edição|تحرير
Analyzing|Analyse en cours|Analizando|正在分析|分析中|Analisando|جارٍ التحليل
No results|Aucun résultat|Sin resultados|无结果|結果なし|Sem resultados|لا توجد نتائج
All categories|Toutes les catégories|Todas las categorías|全部分类|すべてのカテゴリ|Todas as categorias|جميع الفئات
Troubleshooting tips|Conseils de dépannage|Consejos de solución|故障排除提示|トラブルシューティングのヒント|Dicas de solução de problemas|نصائح استكشاف الأخطاء
Keyboard shortcuts overview|Aperçu des raccourcis|Resumen de atajos|快捷键概览|ショートカット一覧|Visão geral de atalhos|نظرة عامة على الاختصارات
Encrypt PDF|Chiffrer le PDF|Cifrar PDF|加密 PDF|PDF を暗号化|Criptografar PDF|تشفير PDF
Decrypt PDF|Déchiffrer le PDF|Descifrar PDF|解密 PDF|PDF の暗号化解除|Descriptografar PDF|فك تشفير PDF
Remove metadata|Supprimer les métadonnées|Eliminar metadatos|移除元数据|メタデータを削除|Remover metadados|إزالة البيانات الوصفية
Add watermark|Ajouter un filigrane|Añadir marca de agua|添加水印|透かしを追加|Adicionar marca d’água|إضافة علامة مائية
Extract pages|Extraire des pages|Extraer páginas|提取页面|ページを抽出|Extrair páginas|استخراج الصفحات
Rotate pages|Tourner les pages|Girar páginas|旋转页面|ページを回転|Girar páginas|تدوير الصفحات
Batch processing|Traitement par lots|Procesamiento por lotes|批量处理|一括処理|Processamento em lote|المعالجة المجمعة
Compare two PDFs|Comparer deux PDF|Comparar dos PDF|对比两个 PDF|2 つの PDF を比較|Comparar dois PDFs|مقارنة ملفي PDF
Digital signature|Signature numérique|Firma digital|数字签名|デジタル署名|Assinatura digital|توقيع رقمي
Timestamp|Horodatage|Marca de tiempo|时间戳|タイムスタンプ|Carimbo de data/hora|طابع زمني
Certificate|Certificat|Certificado|证书|証明書|Certificado|شهادة
Document size|Taille du document|Tamaño del documento|文档大小|文書サイズ|Tamanho do documento|حجم المستند
File saved|Fichier enregistré|Archivo guardado|文件已保存|ファイルを保存しました|Arquivo salvo|تم حفظ الملف
Report created|Rapport créé|Informe creado|报告已生成|レポートが作成されました|Relatório criado|تم إنشاء التقرير
Selection exported|Sélection exportée|Selección exportada|已导出所选内容|選択範囲を書き出しました|Seleção exportada|تم تصدير التحديد
Export failed|Échec de l’exportation|Error al exportar|导出失败|書き出しに失敗しました|Falha na exportação|فشل التصدير
Cannot write to PDF folder|Impossible d’écrire dans le dossier PDF|No se puede escribir en la carpeta del PDF|无法写入 PDF 文件夹|PDF フォルダーに書き込めません|Não é possível gravar na pasta do PDF|تعذر الكتابة إلى مجلد PDF
Check permissions|Vérifier les autorisations|Comprobar permisos|检查权限|権限を確認|Verificar permissões|التحقق من الأذونات
Loading page|Chargement de la page|Cargando página|正在加载页面|ページを読み込み中|Carregando página|جارٍ تحميل الصفحة
Zoom level|Niveau de zoom|Nivel de zoom|缩放级别|ズーム倍率|Nível de zoom|مستوى التكبير
Page layout|Mise en page|Diseño de página|页面布局|ページレイアウト|Layout da página|تخطيط الصفحة
Facing pages|Pages en regard|Páginas opuestas|双页对开|見開きページ|Páginas opostas|صفحات متقابلة
Hand tool|Outil Main|Herramienta Mano|抓手工具|手のひらツール|Ferramenta Mão|أداة اليد
Select tool|Outil Sélection|Herramienta Selección|选择工具|選択ツール|Ferramenta Seleção|أداة التحديد
Find next|Rechercher le suivant|Buscar siguiente|查找下一个|次を検索|Localizar próximo|بحث عن التالي
Find previous|Rechercher le précédent|Buscar anterior|查找上一个|前を検索|Localizar anterior|بحث عن السابق
Match case|Respecter la casse|Coincidir mayúsculas|区分大小写|大文字と小文字を区別|Diferenciar maiúsculas|مطابقة حالة الأحرف
Status|Statut|Estado|状态|ステータス|Status|الحالة
Warning|Avertissement|Advertencia|警告|警告|Aviso|تحذير
Information|Information|Información|信息|情報|Informação|معلومات
Confirmation|Confirmation|Confirmación|确认|確認|Confirmação|تأكيد
Default|Par défaut|Predeterminado|默认|既定|Padrão|افتراضي
Custom|Personnalisé|Personalizado|自定义|カスタム|Personalizado|مخصص
Advanced|Avancé|Avanzado|高级|詳細|Avançado|متقدم
Basic|De base|Básico|基础|基本|Básico|أساسي
Automatic|Automatique|Automático|自动|自動|Automático|تلقائي
Manual|Manuel|Manual|手动|手動|Manual|يدوي
Offline|Hors ligne|Sin conexión|离线|オフライン|Offline|بدون إنترنت
Online|En ligne|En línea|在线|オンライン|Online|متصل
Speech|Lecture vocale|Lectura de voz|语音朗读|音声読み上げ|Leitura de Voz|القراءة الصوتية
Read this page only|Lire cette page uniquement|Leer solo esta página|仅朗读当前页|このページのみ読み上げ|Ler apenas esta página|قراءة هذه الصفحة فقط
Read to end of document|Lire jusqu’à la fin du document|Leer hasta el final del documento|朗读至文档末尾|文書の最後まで読み上げ|Ler até o final do documento|القراءة حتى نهاية المستند
Show / hide Speech Studio bar|Afficher / masquer la barre Studio vocal|Mostrar / ocultar barra del Estudio de voz|显示 / 隐藏语音工作室栏|音声スタジオバーの表示 / 非表示|Mostrar / ocultar barra do Estúdio de Voz|إظهار / إخفاء شريط استوديو الصوت
Create Audiobook (MP3/WAV)|Créer un livre audio (MP3/WAV)|Crear audiolibro (MP3/WAV)|创建有声书 (MP3/WAV)|オーディオブックを作成 (MP3/WAV)|Criar Audiolivro (MP3/WAV)|إنشاء كتاب صوتي (MP3/WAV)
Speech preferences|Préférences vocales|Preferencias de voz|语音首选项|音声設定|Preferências de voz|تفضيلات النطق
Document Translation|Traduction de documents|Traducción de documentos|文档翻译|文書翻訳|Tradução de Documentos|ترجمة المستندات
Auto Detect|Détection automatique|Detección automática|自动检测|自動検出|Detecção Automática|كشف تلقائي
Output Format|Format de sortie|Formato de salida|输出格式|出力形式|Formato de Saída|تنسيق الإخراج
Translate Preview|Traduire l’aperçu|Traducir vista previa|翻译预览|プレビューを翻訳|Traduzir Prévia|ترجمة المعاينة
Translate & Save Document|Traduire et enregistrer le document|Traducir y guardar documento|翻译并保存文档|文書を翻訳して保存|Traduzir e Salvar Documento|ترجمة المستند وحفظه
Copy Translation|Copier la traduction|Copiar traducción|复制译文|翻訳をコピー|Copiar Tradução|نسخ الترجمة
Original Text|Texte d’origine|Texto original|原文|原文|Texto Original|النص الأصلي
Translated Text|Texte traduit|Texto traducido|译文|訳文|Texto Traduzido|النص المترجم
Skip page headers, footers, and navigation menus|Ignorer les en-têtes, pieds de page et menus|Omitir encabezados, pies de página y menús|跳过页眉、页脚和导航菜单|ヘッダー、フッター、ナビゲーションメニューを読み飛ばす|Ignorar cabeçalhos, rodapés e menus|تجاهل الرؤوس والتذييلات وقوائم التنقل
Voice pitch (−50 / +50)|Hauteur de la voix (−50 / +50)|Tono de voz (−50 / +50)|音调 (−50 / +50)|声の高さ (−50 / +50)|Tom da voz (−50 / +50)|طبقة الصوت (−50 / +50)
Security Posture: 100% Local / Masking Enabled|Sécurité : 100 % local / masquage actif|Seguridad: 100 % local / enmascarado activo|安全状态：100% 本地 / 已启用脱敏|セキュリティ状態: 100% ローカル / マスク有効|Segurança: 100% Local / Mascaramento Ativo|الأمان: محلي 100٪ / الإخفاء مفعّل
Clear Chat|Effacer la discussion|Limpiar chat|清空对话|チャットをクリア|Limpar chat|مسح المحادثة
Allow local server only (localhost / 127.0.0.1)|Autoriser uniquement le serveur local (localhost / 127.0.0.1)|Permitir solo servidor local (localhost / 127.0.0.1)|仅允许本地服务器 (localhost / 127.0.0.1)|ローカルサーバーのみ許可 (localhost / 127.0.0.1)|Permitir apenas servidor local (localhost / 127.0.0.1)|السماح بالخادم المحلي فقط (localhost / 127.0.0.1)
+ Customize|+ Personnaliser|+ Personalizar|+ 自定义|+ カスタマイズ|+ Personalizar|+ تخصيص
Create PDF from Multiple Formats|Créer un PDF multiformat|Crear PDF multiformato|从多种格式创建 PDF|複数形式から PDF を作成|Criar PDF de Múltiplos Formatos|إنشاء PDF من تنسيقات متعددة
Replace text|Remplacer le texte|Reemplazar texto|替换文本|テキストを置換|Substituir texto|استبدال النص
Edit Text Block|Éditer bloc de texte|Editar bloque de texto|编辑文本块|テキストブロックを編集|Editar Bloco de Texto|تحرير كتلة النص
Add text|Ajouter du texte|Añadir texto|添加文本|テキストを追加|Adicionar texto|إضافة نص
Vector Drawing|Dessin vectoriel|Dibujo vectorial|矢量绘图|ベクター描画|Desenho Vetorial|رسم متجه
Visual Organizer|Organiseur visuel|Organizador visual|可视化整理|ビジュアル整理|Organizador Visual|المنظم المرئي
Blank page|Page vierge|Página en blanco|空白页|空白ページ|Página em branco|صفحة فارغة
Insert PDF|Insérer un PDF|Insertar PDF|插入 PDF|PDF を挿入|Inserir PDF|إدراج PDF
Page Engineering|Ingénierie de page|Ingeniería de páginas|页面工程|ページ設計|Engenharia de Páginas|هندسة الصفحات
Bates & Headers/Footers|Bates et en-têtes/pieds|Bates y encabezados/pies|Bates 编号与页眉页脚|ベイツ番号・ヘッダー/フッター|Bates e Cabeçalhos/Rodapés|بيتس والرؤوس والتذييلات
Document Preflight|Contrôle du document|Comprobación previa|文档预检|文書プリフライト|Pré-verificação do Documento|فحص المستند المسبق
Sanitize & Ship|Nettoyer et partager|Limpiar y compartir|清理并共享|無害化して共有|Limpar e Compartilhar|تنظيف وتجهيز للمشاركة
AI Assistant|Assistant IA|Asistente de IA|AI 助手|AI アシスタント|Assistente de IA|مساعد الذكاء الاصطناعي
Search a folder|Rechercher un dossier|Buscar en carpeta|搜索文件夹|フォルダー内を検索|Pesquisar na pasta|البحث في مجلد
Security Center|Centre de sécurité|Centro de seguridad|安全中心|セキュリティセンター|Central de Segurança|مركز الأمان
Permanently redact|Biffer définitivement|Censurar permanentemente|永久密文涂黑|完全に墨消し|Redigir permanentemente|طمس دائم
Smart PII Redact|Biffure PII intelligente|Censura PII inteligente|智能 PII 涂黑|スマート個人情報墨消し|Redação Inteligente de PII|طمس البيانات الشخصية الذكي
Preflight & PDF/A|Contrôle et PDF/A|Preflight y PDF/A|预检与 PDF/A|プリフライト・PDF/A|Preflight e PDF/A|الفحص المسبق و PDF/A
Preflight & PDF/A-2b|Contrôle et PDF/A-2b|Preflight y PDF/A-2b|预检与 PDF/A-2b|プリフライトと PDF/A-2b|Preflight e PDF/A-2b|الفحص المسبق و PDF/A-2b
Batch Forms & Data|Formulaires et lots|Formularios y lotes|批量表单与数据|一括フォーム・データ|Formulários e Dados em Lote|النماذج والبيانات المجمعة
Read Aloud|Lecture à voix haute|Leer en voz alta|大声朗读|音声読み上げ|Ler em Voz Alta|القراءة بصوت عالٍ
Batch Workflow|Traitement par lots|Flujo por lotes|批量工作流|一括ワークフロー|Fluxo em Lote|سير العمل المجمع
Niche Playbook|Workflow spécialisé|Flujo especializado|专业工作流|専門ワークフロー|Fluxo Especializado|مسار عمل متخصص
Niche Playbooks|Workflows spécialisés|Flujos especializados|专业工作流|専門ワークフロー|Fluxos Especializados|مسارات عمل متخصصة
All Tools|Tous les outils|Todas las herramientas|所有工具|すべてのツール|Todas as Ferramentas|جميع الأدوات
Playbooks|Workflows|Flujos de trabajo|工作流|ワークフロー|Fluxos de Trabalho|مسارات العمل
Command Palette  Ctrl+Shift+P|Palette de commandes  Ctrl+Shift+P|Paleta de comandos  Ctrl+Shift+P|命令面板  Ctrl+Shift+P|コマンドパレット  Ctrl+Shift+P|Paleta de Comandos  Ctrl+Shift+P|لوحة الأوامر  Ctrl+Shift+P
Command Palette (Ctrl+Shift+P)|Palette de commandes (Ctrl+Shift+P)|Paleta de comandos (Ctrl+Shift+P)|命令面板 (Ctrl+Shift+P)|コマンドパレット (Ctrl+Shift+P)|Paleta de Comandos (Ctrl+Shift+P)|لوحة الأوامر (Ctrl+Shift+P)
Toggle Studio Panel (Ctrl+Shift+I)|Afficher / masquer Studio (Ctrl+Shift+I)|Mostrar / ocultar Estudio (Ctrl+Shift+I)|切换工作室面板 (Ctrl+Shift+I)|スタジオパネルを切替 (Ctrl+Shift+I)|Alternar Painel do Estúdio (Ctrl+Shift+I)|إظهار / إخفاء لوحة الاستوديو (Ctrl+Shift+I)
Switch to light theme|Passer au thème clair|Cambiar a tema claro|切换为浅色主题|ライトテーマに切替|Mudar para tema claro|التبديل إلى المظهر الفاتح
Switch to dark theme|Passer au thème sombre|Cambiar a tema oscuro|切换为深色主题|ダークテーマに切替|Mudar para tema escuro|التبديل إلى المظهر الداكن
Dark interface theme|Thème d’interface sombre|Tema de interfaz oscuro|深色界面主题|ダーク UI テーマ|Tema de interface escuro|مظهر واجهة داكن
Navigation and search|Navigation et recherche|Navegación y búsqueda|导航与搜索|ナビゲーションと検索|Navegação e pesquisa|التنقل والبحث
Workspace tools|Outils de l’espace|Herramientas del espacio|工作区工具|ワークスペースツール|Ferramentas da área de trabalho|أدوات مساحة العمل
Fit page|Ajuster à la page|Ajustar a la página|适合页面|ページ全体に合わせる|Ajustar à página|ملاءمة الصفحة
Hand Tool|Outil Main|Herramienta Mano|抓手工具|手のひらツール|Ferramenta Mão|أداة اليد
Two-Page View|Vue double page|Vista de dos páginas|双页视图|見開き表示|Visualização em Duas Páginas|عرض صفحتين
Sidebar|Panneau latéral|Barra lateral|侧边栏|サイドバー|Barra Lateral|الشريط الجانبي
Save (automatic)|Enregistrer (automatique)|Guardar (automático)|保存（自动）|保存（自動）|Salvar (automático)|حفظ (تلقائي)
Alternative redo|Répétition alternative|Rehacer alternativo|备用重做|代替やり直し|Refazer alternativo|إعادة بديلة
Apply order from left panel|Appliquer l’ordre du panneau|Aplicar orden del panel izquierdo|应用左侧面板顺序|左パネルの順序を適用|Aplicar ordem do painel esquerdo|تطبيق الترتيب من اللوحة اليسرى
Exit full screen|Quitter le plein écran|Salir de pantalla completa|退出全屏|全画面を終了|Sair da tela cheia|الخروج من ملء الشاشة
Split view (Side by side)|Vue scindée (côte à côte)|Vista dividida (lado a lado)|分屏视图（并排）|分割表示（並べて表示）|Visualização dividida (lado a lado)|عرض مقسم (جنبًا إلى جنب)
Use system language|Langue du système|Usar idioma del sistema|使用系统语言|システム言語を使用|Usar idioma do sistema|استخدام لغة النظام
◀ Prev|◀ Préc.|◀ Ant.|◀ 上一句|◀ 前へ|◀ Ant.|◀ السابق
Next ▶|Suiv. ▶|Sig. ▶|下一句 ▶|次へ ▶|Próx. ▶|التالي ▶
Watch Folder|Dossier surveillé|Carpeta vigilada|监控文件夹|監視フォルダー|Pasta Monitorada|المجلد المراقب
Table → Excel/JSON|Tableau → Excel/JSON|Tabla → Excel/JSON|表格 → Excel/JSON|表 → Excel/JSON|Tabela → Excel/JSON|جدول ← Excel/JSON
Audiobook|Livre audio|Audiolibro|有声书|オーディオブック|Audiolivro|كتاب صوتي
Word editing|Édition de mots|Edición de palabras|词语编辑|単語編集|Edição de palavras|تحرير الكلمات
Replace word|Remplacer le mot|Reemplazar palabra|替换词语|単語を置換|Substituir palavra|استبدال كلمة
Delete word|Supprimer le mot|Eliminar palabra|删除词语|単語を削除|Excluir palavra|حذف كلمة
Text file|Fichier texte|Archivo de texto|文本文件|テキストファイル|Arquivo de texto|ملف نصي
Selected pages|Pages sélectionnées|Páginas seleccionadas|所选页面|選択ページ|Páginas selecionadas|الصفحات المحددة
Export selected pages|Exporter les pages sélectionnées|Exportar páginas seleccionadas|导出所选页面|選択ページを書き出す|Exportar páginas selecionadas|تصدير الصفحات المحددة
Measure 2D distance|Mesurer distance 2D|Medir distancia 2D|测量 2D 距离|2D 距離を測定|Medir distância 2D|قياس المسافة ثنائية الأبعاد
Measure 2D area & perimeter|Mesurer surface et périmètre 2D|Medir área y perímetro 2D|测量 2D 面积和周长|2D 面積・周囲長を測定|Medir área e perímetro 2D|قياس المساحة والمحيط ثنائي الأبعاد
Smart block text editor|Éditeur de blocs intelligent|Editor inteligente de bloques|智能块文本编辑器|スマートブロックテキスト編集|Editor inteligente de blocos de texto|محرر كتل النص الذكي
Auto-detect form fields|Détecter auto les champs|Detectar campos automáticamente|自动识别表单字段|フォームフィールドを自動検出|Detectar campos de formulário automaticamente|اكتشاف حقول النموذج تلقائيًا
Advanced form data & batch generation|Données de formulaire avancées|Datos de formulario y lotes|高级表单数据与批量生成|高度なフォームデータと一括生成|Dados avançados de formulário e geração em lote|بيانات النماذج المتقدمة والإنشاء المجمع
Insert signature image|Insérer une image de signature|Insertar imagen de firma|插入签名图像|署名画像を挿入|Inserir imagem de assinatura|إدراج صورة التوقيع
Add stamp|Ajouter un tampon|Añadir sello|添加图章|スタンプを追加|Adicionar carimbo|إضافة ختم
Add vector shapes & drawings|Ajouter formes vectorielles|Añadir formas vectoriales|添加矢量图形与绘图|ベクター図形と描画を追加|Adicionar formas vetoriais e desenhos|إضافة أشكال ورسومات متجهة
Highlight selection|Surligner la sélection|Resaltar selección|高亮所选内容|選択範囲をハイライト|Realçar seleção|تمييز التحديد
Underline selection|Souligner la sélection|Subrayar selección|为所选内容加下划线|選択範囲に下線|Sublinhar seleção|تسطير التحديد
Strike through selection|Barrer la sélection|Tachar selección|为所选内容加删除线|選択範囲に取り消し線|Tachar seleção|يتوسط التحديد خط
Edit / auto-generate bookmarks|Éditer / auto-générer les signets|Editar / autogenerar marcadores|编辑 / 自动生成书签|しおりを編集 / 自動生成|Editar / gerar marcadores automaticamente|تحرير / إنشاء الإشارات المرجعية تلقائيًا
Visual page organizer|Organiseur visuel de pages|Organizador visual de páginas|可视化页面管理器|ビジュアルページ整理|Organizador visual de páginas|منظم الصفحات المرئي
Page engineering (Crop / Resize / N-Up / Booklet)|Ingénierie de page (Rogner / N-Up / Livret)|Ingeniería de páginas (Recortar / N-Up / Folleto)|页面工程（裁剪 / 缩放 / 拼版 / 小册子）|ページ設計（トリミング / サイズ変更 / N-Up / 小冊子）|Engenharia de páginas (Cortar / Redimensionar / N-Up / Livreto)|هندسة الصفحات (قص / تغيير الحجم / N-Up / كتيب)
Document information|Informations du document|Información del documento|文档信息|文書情報|Informações do documento|معلومات المستند
AI Trace Detection|Détection des traces d’IA|Detección de rastros de IA|AI 痕迹检测|AI 痕跡検出|Detecção de Vestígios de IA|اكتشاف آثار الذكاء الاصطناعي
One-click sanitize & ship|Nettoyer et partager en 1 clic|Limpiar y compartir en 1 clic|一键清理并准备共享|ワンクリック無害化・共有|Limpar e preparar em 1 clique|تنظيف وتجهيز للمشاركة بنقرة واحدة
Security and permissions center|Centre sécurité et autorisations|Centro de seguridad y permisos|安全与权限中心|セキュリティ・権限センター|Central de segurança e permissões|مركز الأمان والأذونات
PDF password protection|Protection par mot de passe PDF|Protección con contraseña PDF|PDF 密码保护|PDF パスワード保護|Proteção por senha do PDF|حماية PDF بكلمة مرور
Permanently redact selected area|Biffer définitivement la zone|Censurar área seleccionada|永久涂黑所选区域|選択範囲を完全に墨消し|Redigir permanentemente a área selecionada|طمس المنطقة المحددة نهائيًا
Smart PII auto-redaction|Biffure auto PII intelligente|Censura automática de PII|智能 PII 自动涂黑|スマート個人情報自動墨消し|Redação automática inteligente de PII|الطمس التلقائي الذكي للبيانات الشخصية
Remove document metadata|Supprimer les métadonnées|Eliminar metadatos del documento|移除文档元数据|文書のメタデータを削除|Remover metadados do documento|إزالة البيانات الوصفية للمستند
Compress PDF and space audit|Compresser et audit d’espace|Comprimir PDF y auditoría|压缩 PDF 与空间审计|PDF 圧縮と容量監査|Comprimir PDF e auditoria de espaço|ضغط PDF وتدقيق المساحة
Lossless PDF optimization|Optimisation PDF sans perte|Optimización PDF sin pérdida|无损 PDF 优化|可逆 PDF 最適化|Otimização PDF sem perdas|تحسين PDF بدون فقدان الجودة
Bates numbering & Headers/Footers|Numérotation Bates et en-têtes|Numeración Bates y encabezados|Bates 编号与页眉页脚|ベイツ番号・ヘッダー/フッター|Numeração Bates e Cabeçalhos/Rodapés|ترقيم بيتس والرؤوس والتذييلات
Reading and display preferences|Préférences de lecture et affichage|Preferencias de lectura y vista|阅读与显示首选项|閲覧と表示の環境設定|Preferências de leitura e exibição|تفضيلات القراءة والعرض
Drag & drop a PDF file|Glissez-déposez un fichier PDF|Arrastre y suelte un PDF|拖放 PDF 文件|PDF ファイルをドラッグ＆ドロップ|Arraste e solte um arquivo PDF|اسحب وأفلت ملف PDF
or click here to browse|ou cliquez ici pour parcourir|o haga clic aquí para examinar|或点击此处浏览文件|またはクリックしてファイルを選択|ou clique aqui para procurar|أو انقر هنا للاستعراض
ONE-CLICK NICHE PLAYBOOKS|WORKFLOWS SPÉCIALISÉS EN 1 CLIC|FLUJOS DE TRABAJO EN 1 CLIC|一键专业工作流|ワンクリック専門ワークフロー|FLUXOS ESPECIALIZADOS EM 1 CLIQUE|مسارات عمل بنقرة واحدة
TIP  Ctrl+Shift+P: Command Palette  •  Ctrl+O: Open  •  Ctrl+F: Find  •  Ctrl+P: Print  •  F4: Sidebar|ASTUCE  Ctrl+Shift+P : Palette  •  Ctrl+O : Ouvrir  •  Ctrl+F : Rechercher  •  Ctrl+P : Imprimer  •  F4 : Panneau|CONSEJO  Ctrl+Shift+P: Paleta  •  Ctrl+O: Abrir  •  Ctrl+F: Buscar  •  Ctrl+P: Imprimir  •  F4: Panel|提示  Ctrl+Shift+P: 命令面板  •  Ctrl+O: 打开  •  Ctrl+F: 查找  •  Ctrl+P: 打印  •  F4: 侧边栏|ヒント  Ctrl+Shift+P: コマンドパレット  •  Ctrl+O: 開く  •  Ctrl+F: 検索  •  Ctrl+P: 印刷  •  F4: サイドバー|DICA  Ctrl+Shift+P: Paleta  •  Ctrl+O: Abrir  •  Ctrl+F: Buscar  •  Ctrl+P: Imprimir  •  F4: Barra Lateral|تلميح  Ctrl+Shift+P: لوحة الأوامر  •  Ctrl+O: فتح  •  Ctrl+F: بحث  •  Ctrl+P: طباعة  •  F4: الشريط الجانبي
Open, edit, compress, sign, and audit documents in one workspace. All processing stays on your device.|Ouvrez, modifiez, compressez, signez et vérifiez vos documents localement.|Abra, edite, comprima, firme y audite documentos localmente en un espacio de trabajo.|在一个工作区中打开、编辑、压缩、签名并审计文档。所有处理均在本地完成。|1つのワークスペースで文書の閲覧・編集・圧縮・署名・監査を実行。すべて端末内で処理されます。|Abra, edite, comprima, assine e audite documentos localmente em um único espaço.|افتح المستندات وحررها واضغطها ووقّعها ودققها محليًا في مساحة عمل واحدة.
Contract risk radar, visual version diff, PII redaction, Bates numbering, and PAdES/LTV signature studio.|Radar de risques, comparaison visuelle, biffure PII, numérotation Bates et signature PAdES/LTV.|Radar de riesgos contractuales, comparación visual, censura PII, Bates y firma PAdES/LTV.|合同风险雷达、视觉版本对比、PII 涂黑、Bates 编号及 PAdES/LTV 签名工作室。|契約リスクレーダー、視覚差分比較、個人情報墨消し、ベイツ番号、PAdES/LTV 署名スタジオ。|Radar de riscos contratuais, comparação visual, redação de PII, Bates e assinatura PAdES/LTV.|رادار مخاطر العقود، والمقارنة البصرية، وطمس البيانات الشخصية، وترقيم بيتس، وتوقيع PAdES/LTV.
5-layer AI trace forensics, local OCR, citation-filtered read aloud, DOI checks, and offline summaries.|Analyse IA 5 couches, OCR local, lecture sans citations, vérification DOI et résumés hors ligne.|Análisis de rastros de IA en 5 capas, OCR local, lectura filtrada, DOI y resúmenes sin conexión.|5 层 AI 痕迹取证、本地 OCR、引用过滤朗读、DOI 核验及离线摘要。|5層 AI 痕跡分析、ローカル OCR、引用除外読み上げ、DOI 検証、オフライン要約。|Análise de vestígios de IA em 5 camadas, OCR local, leitura filtrada, DOI e resumos offline.|تحليل آثار الذكاء الاصطناعي من 5 طبقات، والتعرف الضوئي المحلي، والقراءة المفلترة، وفحص DOI، والملخصات بدون إنترنت.
2D area & perimeter measurement, interactive auto-form detection, Space Audit compression, and page engineering.|Mesure 2D surface/périmètre, détection auto de formulaires, compression et ingénierie de page.|Medición 2D de área/perímetro, detección automática de formularios, compresión e ingeniería de páginas.|二维面积与周长测量、交互式表单自动识别、空间审计压缩与页面工程。|2D 面積・周囲長測定、対話型フォーム自動検出、容量監査圧縮、ページ設計。|Medição 2D de área e perímetro, detecção automática de formulários, compressão e engenharia de páginas.|قياس المساحة والمحيط ثنائي الأبعاد، واكتشاف النماذج التلقائي، وضغط المساحة، وهندسة الصفحات.
Contract Risk & Privacy Audit|Audit risques et confidentialité|Auditoría de contratos y privacidad|合同风险与隐私审计|契約リスク・プライバシー監査|Auditoria de Riscos e Privacidade|تدقيق مخاطر العقود والخصوصية
Scans penalty/termination risks, PII candidates, PAdES signatures, and PDF/A compliance in one click.|Analyse les clauses à risque, les PII, les signatures PAdES et la conformité PDF/A en un clic.|Analiza riesgos de penalización/rescisión, datos PII, firmas PAdES y PDF/A en un clic.|一键扫描违约/终止风险、PII 候选信息、PAdES 签名和 PDF/A 合规性。|違約・解除リスク、個人情報候補、PAdES 署名、PDF/A 準拠をワンクリックで検査します。|Verifica riscos de multa/rescisão, PII, assinaturas PAdES e conformidade PDF/A em um clique.|يفحص مخاطر الغرامات والفسخ والبيانات الشخصية وتوقيعات PAdES وتوافق PDF/A بنقرة واحدة.
Privacy Cleanroom & Sharing Readiness|Préparation confidentielle au partage|Limpieza de privacidad antes de compartir|隐私清理与共享准备|プライバシー無害化・共有前チェック|Preparação de Privacidade para Compartilhamento|التنظيف للخصوصية والجاهزية للمشاركة
Inventories PII, embedded attachments, comments, and metadata leaks before sharing.|Inventorie les PII, pièces jointes, commentaires et métadonnées avant le partage.|Inventaría PII, adjuntos, comentarios y fugas de metadatos antes de compartir.|在共享前清点 PII、嵌入附件、批注和元数据泄露。|共有前に個人情報、添付ファイル、注釈、メタデータ漏えいを棚卸しします。|Inventaria PII, anexos, comentários e vazamentos de metadados antes de compartilhar.|يجرد البيانات الشخصية والمرفقات والتعليقات وتسريبات البيانات الوصفية قبل المشاركة.
Academic Integrity, AI Trace & DOI Audit|Intégrité académique, traces IA et DOI|Integridad académica, rastros de IA y DOI|学术诚信、AI 痕迹与 DOI 审计|学術的公正性・AI 痕跡・DOI 監査|Integridade Acadêmica, Vestígios de IA e DOI|النزاهة الأكاديمية وآثار الذكاء الاصطناعي و DOI
Inspects 5-layer AI traces, DOI references, and scanned pages requiring OCR.|Analyse les traces d’IA 5 couches, les références DOI et les pages nécessitant un OCR.|Examina rastros de IA en 5 capas, referencias DOI y páginas que requieren OCR.|检查 5 层 AI 痕迹、DOI 参考文献以及需要 OCR 的扫描页面。|5層 AI 痕跡、DOI 参照、OCR が必要なスキャンページを検査します。|Inspeciona vestígios de IA em 5 camadas, referências DOI e páginas que exigem OCR.|يفحص آثار الذكاء الاصطناعي من 5 طبقات ومراجع DOI والصفحات الممسوحة ضوئيًا التي تتطلب OCR.
Technical Drawing & Deliverable Check|Contrôle technique et livrables|Control de planos técnicos y entregables|技术图纸与交付件检查|技術図面・成果物チェック|Verificação Técnica e de Entregáveis|فحص الرسومات الفنية وحزمة التسليم
Measures file space audit, detectable form fields, low-DPI images, and preflight issues.|Mesure la répartition d’espace, les champs de formulaire, les images basse résolution et le contrôle.|Mide el uso de espacio, campos detectables, imágenes de bajo DPI y problemas de preflight.|测量文件空间占用、可识别表单字段、低 DPI 图像和预检问题。|容量内訳、検出可能なフォーム、低 DPI 画像、プリフライト問題を測定します。|Mede uso de espaço, campos detectáveis, imagens de baixo DPI e falhas de preflight.|يقيس توزيع مساحة الملف وحقول النماذج القابلة للاكتشاف والصور منخفضة الدقة ومشكلات الفحص المسبق.
Drag-drop reorder • rotate • duplicate • insert|Glisser-déposer • pivoter • dupliquer • insérer|Arrastrar y ordenar • girar • duplicar • insertar|拖拽排序 • 旋转 • 复制 • 插入|ドラッグ並べ替え • 回転 • 複製 • 挿入|Arrastar e ordenar • girar • duplicar • inserir|سحب وإفلات للترتيب • تدوير • تكرار • إدراج
Optimize images and reduce file size|Optimiser les images et réduire la taille|Optimizar imágenes y reducir tamaño|优化图像并减小文件体积|画像を最適化してファイルサイズを縮小|Otimizar imagens e reduzir o tamanho|تحسين الصور وتقليل حجم الملف
One-click PII redaction • strip metadata/attachments • flatten|Biffure PII 1 clic • nettoyer métadonnées • aplatir|Censura PII en 1 clic • limpiar metadatos • aplanar|一键 PII 涂黑 • 清理元数据/附件 • 展平|ワンクリック個人情報墨消し • メタデータ削除 • 平坦化|Redação PII em 1 clique • limpar metadados • achatar|طمس البيانات الشخصية • إزالة البيانات الوصفية والمرفقات • تسطيح
Edit paragraphs with automatic background matching|Modifier les paragraphes avec fond auto|Editar párrafos con ajuste automático de fondo|自动匹配背景色编辑段落|背景色を自動一致させて段落を編集|Editar parágrafos com ajuste automático de fundo|تحرير الفقرات مع مطابقة الخلفية تلقائيًا
Offline summary • Q&A • contract risk radar|Résumé hors ligne • Q&R • radar de risques|Resumen sin conexión • preguntas • radar de riesgos|离线摘要 • 问答 • 合同风险雷达|オフライン要約 • Q&A • 契約リスクレーダー|Resumo offline • perguntas • radar de riscos|ملخص بدون إنترنت • أسئلة وأجوبة • رادار مخاطر العقود
Compare two PDF versions with a pixel diff map|Comparer deux PDF par carte de différences|Comparar dos versiones con mapa de píxeles|用像素差异图对比两个 PDF 版本|ピクセル差分マップで 2 つの PDF を比較|Comparar duas versões com mapa de diferenças|مقارنة نسختين من PDF بخريطة فروق البكسل
Redact PII and strip attachments & metadata in one step|Biffer les PII et supprimer métadonnées en une étape|Censurar PII y limpiar adjuntos en un paso|一步完成 PII 涂黑与附件/元数据清理|1 ステップで個人情報墨消しと添付・メタデータ削除|Redigir PII e remover anexos e metadados em uma etapa|طمس البيانات الشخصية وإزالة المرفقات والبيانات الوصفية بخطوة واحدة
Find every pixel and line difference between contract versions|Trouver chaque différence entre versions de contrat|Encontrar cada diferencia de píxel y línea|找出合同版本间的每一处像素和行差异|契約書バージョン間のあらゆるピクセル・行の差分を検出|Encontrar cada diferença de pixel e linha entre contratos|اكتشاف كل فرق بكسل وسطر بين نسخ العقود
Extract penalty, termination, due-date, and risk clauses instantly|Extraire pénalités, résiliation, délais et risques|Extraer cláusulas de penalización, rescisión y riesgo|即时提取违约、终止、期限及风险条款|違約・解除・期限・リスク条項を即座に抽出|Extrair cláusulas de multa, rescisão, prazos e riscos|استخراج بنود الغرامات والفسخ والمواعيد والمخاطر فورًا
Certificates & Signatures|Certificats et signatures|Certificados y firmas|证书与签名|証明書と署名|Certificados e Assinaturas|الشهادات والتوقيعات
Visible PAdES-B/T signatures, DocMDP, and offline LTV/DSS report|Signatures PAdES-B/T, DocMDP et rapport LTV/DSS|Firmas PAdES-B/T visibles, DocMDP e informe LTV/DSS|可见 PAdES-B/T 签名、DocMDP 与离线 LTV/DSS 报告|可視 PAdES-B/T 署名、DocMDP、オフライン LTV/DSS レポート|Assinaturas PAdES-B/T visíveis, DocMDP e relatório LTV/DSS|توقيعات PAdES-B/T مرئية و DocMDP وتقرير LTV/DSS بدون إنترنت
Apply sequential Bates numbers to legal & archive files|Appliquer une numérotation Bates séquentielle|Aplicar numeración Bates secuencial a archivos|为法律和档案文件添加连续 Bates 编号|法務・アーカイブ文書に連続ベイツ番号を付与|Aplicar numeração Bates sequencial em processos e arquivos|تطبيق ترقيم بيتس التسلسلي على الملفات القانونية والأرشيفية
Font/DPI audit and PDF/A-2b export for official archives|Audit polices/DPI et export PDF/A-2b officiel|Auditoría de fuentes/DPI y exportación PDF/A-2b|官方档案的字体/DPI 审计与 PDF/A-2b 导出|公的アーカイブ向けのフォント/DPI 監査と PDF/A-2b 出力|Auditoria de fontes/DPI e exportação PDF/A-2b|تدقيق الخطوط والدقة وتصدير PDF/A-2b للأرشيفات الرسمية
5-layer LLM trace, Markdown leak, and stylometry analysis|Traces LLM 5 couches, Markdown et stylométrie|Rastros LLM en 5 capas, Markdown y estilometría|5 层 LLM 痕迹、Markdown 泄露与文体学分析|5層 LLM 痕跡・Markdown 漏えい・文体分析|Vestígios de LLM em 5 camadas, Markdown e estilometria|تحليل آثار النماذج اللغوية وتسرب Markdown والأسلوب في 5 طبقات
Offline summary, key concepts, and grounded Q&A|Résumé hors ligne, concepts clés et Q&R|Resumen sin conexión, conceptos clave y Q&A|离线摘要、关键概念与基于原文的问答|オフライン要約、重要概念、根拠付き Q&A|Resumo offline, conceitos-chave e perguntas fundamentadas|ملخص بدون إنترنت ومفاهيم أساسية وأسئلة وأجوبة موثقة
Add local Turkish/English OCR to scanned articles and books|Ajouter un OCR local aux articles et livres scannés|Añadir OCR local a artículos y libros escaneados|为扫描论文和书籍添加本地 OCR|スキャンした論文や書籍にローカル OCR を追加|Adicionar OCR local a artigos e livros digitalizados|إضافة OCR محلي للمقالات والكتب الممسوحة ضوئيًا
Persistent PDF Index|Index PDF permanent|Índice PDF persistente|持久 PDF 索引|永続 PDF インデックス|Índice PDF Persistente|فهرس PDF الدائم
Index and search your archive via local SQLite FTS5|Indexer et rechercher via SQLite FTS5 local|Indexar y buscar con SQLite FTS5 local|通过本地 SQLite FTS5 索引并搜索存档|ローカル SQLite FTS5 でアーカイブを索引・検索|Indexar e pesquisar seu arquivo via SQLite FTS5 local|فهرسة أرشيفك والبحث فيه عبر SQLite FTS5 المحلي
Compare peer-review revisions and drafts side by side|Comparer les révisions et brouillons côte à côte|Comparar revisiones y borradores lado a lado|并排对比审稿修订与草稿|査読修正版と草稿を並べて比較|Comparar revisões e rascunhos lado a lado|مقارنة المراجعات والمسودات جنبًا إلى جنب
2D Area & Perimeter Measurement|Mesure 2D surface et périmètre|Medición 2D de área y perímetro|二维面积与周长测量|2D 面積・周囲長測定|Medição 2D de Área e Perímetro|قياس المساحة والمحيط ثنائي الأبعاد
Measure scaled polygon area/perimeter in plans & drawings|Mesurer surface/périmètre à l’échelle sur plans|Medir área/perímetro a escala en planos|测量图纸和平面图中按比例的多边形面积/周长|図面や平面図で縮尺付き多角形の面積・周囲長を測定|Medir área e perímetro em escala em plantas e desenhos|قياس مساحة ومحيط المضلعات بمقياس الرسم في المخططات
Convert flat PDF forms into interactive PDF form fields|Convertir les PDF plats en formulaires interactifs|Convertir formularios planos en formularios interactivos|将静态 PDF 表单转换为交互式 PDF 表单字段|フラットな PDF を対話型 PDF フォームに変換|Converter formulários planos em campos de formulário interativos|تحويل نماذج PDF المسطحة إلى حقول نموذج PDF تفاعلية
Space Audit inspection and DPI-based image compression|Audit d’espace et compression d’images par DPI|Auditoría de espacio y compresión por DPI|空间审计与基于 DPI 的图像压缩|容量監査と DPI ベース画像圧縮|Auditoria de espaço e compressão de imagens por DPI|فحص المساحة وضغط الصور حسب الدقة
Manage sheet and page order with drag-and-drop|Organiser planches et pages par glisser-déposer|Organizar láminas y páginas arrastrando|通过拖拽管理图纸与页面顺序|ドラッグ＆ドロップでシートやページ順を整理|Organizar pranchas e páginas com arrastar e soltar|إدارة ترتيب اللوحات والصفحات بالسحب والإفلات
Crop, resize to A4/Letter, N-Up, and booklet imposition|Rogner, A4/Letter, N-Up et imposition de livret|Recortar, A4/Carta, N-Up e imposición de folleto|裁剪、调整为 A4/Letter、拼版与小册子排版|トリミング、A4/Letter リサイズ、N-Up、小冊子面付け|Cortar, redimensionar para A4/Carta, N-Up e livreto|قص وتغيير الحجم إلى A4/Letter و N-Up وترتيب الكتيبات
Vector Shapes & Drawing|Formes vectorielles et dessin|Formas vectoriales y dibujo|矢量图形与绘图|ベクター図形と描画|Formas Vetoriais e Desenho|الأشكال المتجهة والرسم
Add rectangles, arrows, lines, and freehand marks onto plans|Ajouter rectangles, flèches, lignes et tracés|Añadir rectángulos, flechas, líneas y trazos|在图纸上添加矩形、箭头、线条和手绘标记|図面上に矩形・矢印・線・フリーハンドを追加|Adicionar retângulos, setas, linhas e traços em plantas|إضافة مستطيلات وأسهم وخطوط ورسوم حرة على المخططات
Smart Table Extractor (Excel/CSV/JSON)|Extracteur de tableaux intelligent (Excel/CSV/JSON)|Extractor inteligente de tablas (Excel/CSV/JSON)|智能表格提取器 (Excel/CSV/JSON)|スマート表抽出 (Excel/CSV/JSON)|Extrator Inteligente de Tabelas (Excel/CSV/JSON)|مستخرج الجداول الذكي (Excel/CSV/JSON)
PNG images|Images PNG|Imágenes PNG|PNG 图像|PNG 画像|Imagens PNG|صور PNG
Restore open tabs and session on launch|Restaurer les onglets et la session au démarrage|Restaurar pestañas y sesión al iniciar|启动时恢复打开的标签页和会话|起動時に開いていたタブとセッションを復元|Restaurar abas e sessão ao iniciar|استعادة التبويبات المفتوحة والجلسة عند التشغيل
Pin / Unpin|Épingler / Désépingler|Fijar / Desfijar|固定 / 取消固定|ピン留め / 解除|Fixar / Desafixar|تثبيت / إلغاء التثبيت
Add Custom Stamp|Ajouter un tampon personnalisé|Añadir sello personalizado|添加自定义图章|カスタムスタンプを追加|Adicionar Carimbo Personalizado|إضافة ختم مخصص
Signature Vault|Coffre de signatures|Bóveda de firmas|签名库|署名保管庫|Cofre de Assinaturas|خزنة التوقيعات
Choose saved signature|Choisir une signature enregistrée|Elegir firma guardada|选择已保存的签名|保存済み署名を選択|Escolher assinatura salva|اختر توقيعًا محفوظًا
Save to Vault|Enregistrer dans le coffre|Guardar en la bóveda|保存到签名库|保管庫に保存|Salvar no Cofre|حفظ في الخزنة
Quantoria • Advanced PDF Merge|Quantoria • Fusion PDF avancée|Quantoria • Fusión PDF avanzada|Quantoria • 高级 PDF 合并|Quantoria • 高度な PDF 結合|Quantoria • Mesclagem Avançada de PDF|Quantoria • دمج PDF المتقدم
Merge & Save|Fusionner et enregistrer|Combinar y guardar|合并并保存|結合して保存|Mesclar e Salvar|دمج وحفظ
Add automatic bookmark per document|Ajouter un signet automatique par document|Añadir marcador automático por documento|为每个文档添加自动书签|文書ごとに自動しおりを追加|Adicionar marcador automático por documento|إضافة إشارة مرجعية تلقائية لكل مستند
Page Range (blank = all)|Plage de pages (vide = tout)|Rango de páginas (vacío = todo)|页面范围（留空 = 全部）|ページ範囲（空欄 = すべて）|Intervalo de páginas (vazio = tudo)|نطاق الصفحات (فارغ = الكل)
Bookmark Title|Titre du signet|Título del marcador|书签标题|しおりのタイトル|Título do Marcador|عنوان الإشارة المرجعية
Remove|Retirer|Quitar|移除|削除|Remover|إزالة
Quantoria • Watermark Studio|Quantoria • Studio filigrane|Quantoria • Estudio de marcas de agua|Quantoria • 水印工作室|Quantoria • 透かしスタジオ|Quantoria • Estúdio de Marca d’Água|Quantoria • استوديو العلامة المائية
Text Watermark|Filigrane texte|Marca de agua de texto|文本水印|テキスト透かし|Marca d’Água de Texto|علامة مائية نصية
Image Watermark|Filigrane image|Marca de agua de imagen|图像水印|画像透かし|Marca d’Água de Imagem|علامة مائية بصورة
Center|Centré|Centro|居中|中央|Centro|الوسط
Tile (Repeated)|Mosaïque (répété)|Mosaico (repetido)|平铺（重复）|タイル（繰り返し）|Ladrilho (Repetido)|تجانب (متكرر)
Generate interactive PDF form fields in one click from lines, boxes, and checkboxes|Générer des champs de formulaire interactifs en un clic|Generar campos de formulario interactivos en un clic|一键从线条、方框和复选框生成交互式 PDF 表单字段|線や枠、チェックボックスから対話型フォームをワンクリック生成|Gerar campos de formulário interativos em um clique|إنشاء حقول نموذج PDF تفاعلية بنقرة واحدة
Angle:|Angle :|Ángulo:|角度：|角度:|Ângulo:|الزاوية:
Down ↑|Descendre ↑|Bajar ↑|下移 ↑|下へ ↑|Descer ↑|لأسفل ↑
Up ↑|Monter ↑|Subir ↑|上移 ↑|上へ ↑|Subir ↑|لأعلى ↑
PDF files to merge|Fichiers PDF à fusionner|Archivos PDF para combinar|要合并的 PDF 文件|結合する PDF ファイル|Arquivos PDF para mesclar|ملفات PDF للدمج
Order PDF files to merge; optionally specify page ranges and bookmark titles.|Triez les PDF à fusionner ; précisez plages de pages et signets si besoin.|Ordene los PDF a combinar; especifique rangos y títulos de marcador si lo desea.|排列要合并的 PDF 文件；可选择指定页面范围和书签标题。|結合する PDF の順序を設定し、必要に応じてページ範囲としおりを指定します。|Ordene os PDFs para mesclar; informe intervalos de páginas e marcadores se desejar.|رتّب ملفات PDF للدمج؛ وحدد نطاق الصفحات وعناوين الإشارات اختياريًا.
Select at least one PDF file to merge.|Sélectionnez au moins un fichier PDF à fusionner.|Seleccione al menos un archivo PDF para combinar.|请至少选择一个要合并的 PDF 文件。|結合する PDF ファイルを 1 つ以上選択してください。|Selecione pelo menos um arquivo PDF para mesclar.|اختر ملف PDF واحدًا على الأقل للدمج.
Select at least two PDFs or specify a page range for a single file.|Sélectionnez au moins deux PDF ou indiquez une plage de pages.|Seleccione al menos dos PDF o indique un rango de páginas.|请至少选择两个 PDF 或为单个文件指定页面范围。|2 つ以上の PDF を選択するか、単一ファイルのページ範囲を指定してください。|Selecione pelo menos dois PDFs ou informe um intervalo de páginas.|اختر ملفي PDF على الأقل أو حدد نطاق صفحات لملف واحد.
Watermark Text:|Texte du filigrane :|Texto de marca de agua:|水印文本：|透かしテキスト:|Texto da Marca d’água:|نص العلامة المائية:
Invalid page range|Plage de pages invalide|Rango de páginas no válido|页面范围无效|無効なページ範囲|Intervalo de páginas inválido|نطاق الصفحات غير صالح
Choose Image|Choisir une image|Elegir imagen|选择图像|画像を選択|Escolher Imagem|اختر صورة
Choose image|Choisir une image|Elegir imagen|选择图像|画像を選択|Escolher imagem|اختر صورة
Image:|Image :|Imagen:|图像：|画像:|Imagem:|الصورة:
Position:|Position :|Posición:|位置：|位置:|Posição:|الموضع:
Opacity:|Opacité :|Opacidad:|不透明度：|不透明度:|Opacidade:|الشفافية:
Choose PNG or JPEG|Choisir PNG ou JPEG|Elegir PNG o JPEG|选择 PNG 或 JPEG|PNG または JPEG を選択|Escolher PNG ou JPEG|اختر PNG أو JPEG
Color:|Couleur :|Color:|颜色：|色:|Cor:|اللون:
Page Range:|Plage de pages :|Rango de páginas:|页面范围：|ページ範囲:|Intervalo de páginas:|نطاق الصفحات:
All pages (e.g. 1,3-5)|Toutes les pages (ex. 1,3-5)|Todas las páginas (ej. 1,3-5)|全部页面（如 1,3-5）|すべてのページ（例: 1,3-5）|Todas as páginas (ex. 1,3-5)|كل الصفحات (مثال: 1,3-5)
Font Size:|Taille de police :|Tamaño de fuente:|字体大小：|フォントサイズ:|Tamanho da fonte:|حجم الخط:
Choose a watermark image first.|Choisissez d’abord une image de filigrane.|Elija primero una imagen de marca de agua.|请先选择水印图像。|先に透かし画像を選択してください。|Escolha primeiro uma imagem de marca d’água.|اختر صورة للعلامة المائية أولاً.
Enter watermark text.|Saisissez le texte du filigrane.|Introduzca el texto de la marca de agua.|请输入水印文本。|透かしテキストを入力してください。|Digite o texto da marca d’água.|أدخل نص العلامة المائية.
Stamp text:|Texte du tampon :|Texto del sello:|图章文本：|スタンプテキスト:|Texto do carimbo:|نص الختم:
Choose a signature image first.|Choisissez d’abord une image de signature.|Elija primero una imagen de firma.|请先选择签名图像。|先に署名画像を選択してください。|Escolha primeiro uma imagem de assinatura.|اختر صورة التوقيع أولاً.
Signature name:|Nom de la signature :|Nombre de la firma:|签名名称：|署名名:|Nome da assinatura:|اسم التوقيع:
Choose signature image|Choisir l’image de signature|Elegir imagen de firma|选择签名图像|署名画像を選択|Escolher imagem da assinatura|اختر صورة التوقيع
Open new PDF…|Ouvrir un nouveau PDF…|Abrir nuevo PDF…|打开新 PDF…|新しい PDF を開く…|Abrir novo PDF…|فتح ملف PDF جديد…
Copy file path|Copier le chemin du fichier|Copiar ruta del archivo|复制文件路径|ファイルパスをコピー|Copiar caminho do arquivo|نسخ مسار الملف
Open file location|Ouvrir l’emplacement du fichier|Abrir ubicación del archivo|打开文件位置|ファイルの場所を開く|Abrir local do arquivo|فتح موقع الملف
Pin document|Épingler le document|Fijar documento|固定文档|ドキュメントを固定|Fixar documento|تثبيت المستند
Unpin document|Désépingler le document|Desfijar documento|取消固定文档|固定を解除|Desafixar documento|إلغاء تثبيت المستند
Close this tab|Fermer cet onglet|Cerrar esta pestaña|关闭此标签页|このタブを閉じる|Fechar esta aba|إغلاق علامة التبويب هذه
Close other tabs|Fermer les autres onglets|Cerrar otras pestañas|关闭其他标签页|他のタブを閉じる|Fechar outras abas|إغلاق علامات التبويب الأخرى
Close all PDF tabs|Fermer tous les onglets PDF|Cerrar todas las pestañas PDF|关闭所有 PDF 标签页|すべての PDF タブを閉じる|Fechar todas as abas PDF|إغلاق جميع علامات تبويب PDF
File path copied to clipboard.|Chemin du fichier copié dans le presse-papiers.|Ruta del archivo copiada al portapapeles.|文件路径已复制到剪贴板。|ファイルパスをクリップボードにコピーしました。|Caminho do arquivo copiado para a área de transferência.|تم نسخ مسار الملف إلى الحافظة.
(No recent files)|(Aucun fichier récent)|(Sin archivos recientes)|（无最近文件）|（最近のファイルはありません）|(Nenhum arquivo recente)|(لا توجد ملفات حديثة)
Command Palette  Ctrl+K|Palette de commandes  Ctrl+K|Paleta de comandos  Ctrl+K|命令面板  Ctrl+K|コマンドパレット  Ctrl+K|Paleta de comandos  Ctrl+K|لوحة الأوامر  Ctrl+K
Command Palette (Ctrl+K / Ctrl+Shift+P)|Palette de commandes (Ctrl+K / Ctrl+Shift+P)|Paleta de comandos (Ctrl+K / Ctrl+Shift+P)|命令面板 (Ctrl+K / Ctrl+Shift+P)|コマンドパレット (Ctrl+K / Ctrl+Shift+P)|Paleta de comandos (Ctrl+K / Ctrl+Shift+P)|لوحة الأوامر (Ctrl+K / Ctrl+Shift+P)
Command Palette…|Palette de commandes…|Paleta de comandos…|命令面板…|コマンドパレット…|Paleta de comandos…|لوحة الأوامر…
Quick Action|Action rapide|Acción rápida|快捷操作|クイックアクション|Ação rápida|إجراء سريع
Show in Folder|Afficher dans le dossier|Mostrar en carpeta|在文件夹中显示|フォルダーに表示|Mostrar na pasta|إظهار في المجلد
Document translation finished|Traduction du document terminée|Traducción del documento completada|文档翻译已完成|文書の翻訳が完了しました|Tradução do documento concluída|اكتملت ترجمة المستند
Audio briefing ready|Briefing audio prêt|Resumen de audio listo|语音简报已就绪|音声ブリーフィングの準備ができました|Resumo em áudio pronto|الملخص الصوتي جاهز
Audiobook ready|Livre audio prêt|Audiolibro listo|有声书已就绪|オーディオブックの準備ができました|Audiolivro pronto|الكتاب الصوتي جاهز
Reading mode (Normal / Sepia / Night)|Mode lecture (Normal / Sépia / Nuit)|Modo lectura (Normal / Sepia / Noche)|阅读模式（正常 / 护眼 / 夜间）|読書モード（標準 / セピア / ナイト）|Modo de leitura (Normal / Sépia / Noturno)|وضع القراءة (عادي / بني داكن / ليلي)
Normal page|Page normale|Página normal|正常页面|標準ページ|Página normal|صفحة عادية
Sepia (warm paper)|Sépia (papier chaud)|Sepia (papel cálido)|暖色护眼纸张|セピア（暖色用紙）|Sépia (papel quente)|بني داكن (ورق دافئ)
Smart night reading|Lecture nocturne intelligente|Lectura nocturna inteligente|智能夜间阅读|スマート夜間読書|Leitura noturna inteligente|قراءة ليلية ذكية
Night reading|Lecture nocturne|Lectura nocturna|夜间阅读|夜間読書|Leitura noturna|القراءة الليلية
Reading Mode: Normal Page|Mode lecture : page normale|Modo lectura: página normal|阅读模式：正常页面|読書モード：標準ページ|Modo de leitura: página normal|وضع القراءة: صفحة عادية
Reading Mode: Sepia (Warm Paper)|Mode lecture : sépia (papier chaud)|Modo lectura: sepia (papel cálido)|阅读模式：暖色纸张|読書モード：セピア|Modo de leitura: sépia (papel quente)|وضع القراءة: بني داكن (ورق دافئ)
Reading Mode: Smart Night Reading|Mode lecture : lecture nocturne intelligente|Modo lectura: lectura nocturna inteligente|阅读模式：智能夜间阅读|読書モード：スマート夜間読書|Modo de leitura: leitura noturna inteligente|وضع القراءة: قراءة ليلية ذكية
Switch the PDF paper itself to eye-friendly colors|Adapter les couleurs du papier PDF pour le confort visuel|Ajustar los colores del papel PDF para descansar la vista|将 PDF 纸张切换为护眼配色|PDF 用紙自体を目に優しい配色に切り替えます|Alternar o papel do PDF para cores confortáveis|تبديل خلفية ورق PDF إلى ألوان مريحة للعين
Split View: Side by Side / Stacked|Vue scindée : côte à côte / empilée|Vista dividida: lado a lado / apilada|分屏视图：并排 / 上下|分割表示：左右 / 上下|Visão dividida: lado a lado / empilhada|عرض منقسم: جنبًا إلى جنب / مكدس
Arrange panes horizontally or vertically|Disposer les volets horizontalement ou verticalement|Organizar paneles horizontal o verticalmente|水平或垂直排列窗格|ペインを左右または上下に配置|Organizar painéis na horizontal ou vertical|ترتيب الأجزاء أفقيًا أو عموديًا
Split View: Sync Scrolling|Vue scindée : défilement synchronisé|Vista dividida: desplazamiento sincronizado|分屏视图：同步滚动|分割表示：スクロール同期|Visão dividida: rolagem sincronizada|عرض منقسم: مزامنة التمرير
Scroll both panes together|Faire défiler les deux volets ensemble|Desplazar ambos paneles juntos|同步滚动两个窗格|両方のペインを同時にスクロール|Rolar ambos os painéis juntos|تمرير كلا الجزأين معًا
Split View: Open Another PDF|Vue scindée : ouvrir un autre PDF|Vista dividida: abrir otro PDF|分屏视图：打开另一份 PDF|分割表示：別の PDF を開く|Visão dividida: abrir outro PDF|عرض منقسم: فتح PDF آخر
Open a different PDF in the side pane|Ouvrir un autre PDF dans le volet latéral|Abrir otro PDF en el panel lateral|在侧边窗格中打开另一份 PDF|サイドペインで別の PDF を開く|Abrir outro PDF no painel lateral|فتح ملف PDF مختلف في الجزء الجانبي
Cite|Citer|Citar|引用|引用|Citar|اقتباس
Copy as Citation (APA 7)|Copier comme citation (APA 7)|Copiar como cita (APA 7)|复制为引文 (APA 7)|引用としてコピー (APA 7)|Copiar como citação (APA 7)|نسخ كاقتباس (APA 7)
Citation & Bibliography (APA 7 / BibTeX / RIS)…|Citation et bibliographie (APA 7 / BibTeX / RIS)…|Citas y bibliografía (APA 7 / BibTeX / RIS)…|引文与参考文献 (APA 7 / BibTeX / RIS)…|引用と参考文献 (APA 7 / BibTeX / RIS)…|Citações e bibliografia (APA 7 / BibTeX / RIS)…|الاقتباسات والمراجع (APA 7 / BibTeX / RIS)…
Citation & Bibliography (APA 7 / BibTeX / RIS)|Citation et bibliographie (APA 7 / BibTeX / RIS)|Citas y bibliografía (APA 7 / BibTeX / RIS)|引文与参考文献 (APA 7 / BibTeX / RIS)|引用と参考文献 (APA 7 / BibTeX / RIS)|Citações e bibliografia (APA 7 / BibTeX / RIS)|الاقتباسات والمراجع (APA 7 / BibTeX / RIS)
Generate APA 7, BibTeX, RIS references and page-cited quotes|Générer des références APA 7, BibTeX, RIS et des citations paginées|Generar referencias APA 7, BibTeX, RIS y citas con página|生成 APA 7、BibTeX、RIS 文献和带页码引文|APA 7・BibTeX・RIS 参考文献とページ付き引用を生成|Gerar referências APA 7, BibTeX, RIS e citações com página|إنشاء مراجع APA 7 وBibTeX وRIS واقتباسات بأرقام الصفحات
Quantoria • Citation & Bibliography (APA 7 / BibTeX / RIS)|Quantoria • Citation et bibliographie (APA 7 / BibTeX / RIS)|Quantoria • Citas y bibliografía (APA 7 / BibTeX / RIS)|Quantoria • 引文与参考文献 (APA 7 / BibTeX / RIS)|Quantoria • 引用と参考文献 (APA 7 / BibTeX / RIS)|Quantoria • Citações e bibliografia (APA 7 / BibTeX / RIS)|Quantoria • الاقتباسات والمراجع (APA 7 / BibTeX / RIS)
Fill via Crossref DOI|Remplir via Crossref DOI|Rellenar mediante DOI Crossref|通过 Crossref DOI 填充|Crossref DOI から自動入力|Preencher via DOI Crossref|تعبئة عبر Crossref DOI
One author per line (Family, Given)|Un auteur par ligne (Nom, Prénom)|Un autor por línea (Apellido, Nombre)|每行一位作者（姓, 名）|1行に1著者（姓, 名）|Um autor por linha (Sobrenome, Nome)|مؤلف واحد في كل سطر (اللقب، الاسم)
Authors:|Auteurs :|Autores:|作者：|著者:|Autores:|المؤلفون:
Title:|Titre :|Título:|标题：|タイトル:|Título:|العنوان:
Journal / Source:|Revue / Source :|Revista / Fuente:|期刊 / 来源：|雑誌 / 出典:|Revista / Fonte:|المجلة / المصدر:
Year:|Année :|Año:|年份：|年:|Ano:|السنة:
Volume:|Volume :|Volumen:|卷：|巻:|Volume:|المجلد:
Issue:|Numéro :|Número:|期：|号:|Número:|العدد:
Pages:|Pages :|Páginas:|页码：|ページ:|Páginas:|الصفحات:
Style Language:|Langue du style :|Idioma del estilo:|格式语言：|書式言語:|Idioma do estilo:|لغة التنسيق:
Publisher:|Éditeur :|Editorial:|出版社：|出版社:|Editora:|الناشر:
In-Text Quote|Citation dans le texte|Cita en el texto|文内引文|文中引用|Citação no texto|اقتباس ضمن النص
Copy APA 7|Copier APA 7|Copiar APA 7|复制 APA 7|APA 7 をコピー|Copiar APA 7|نسخ APA 7
Copy BibTeX|Copier BibTeX|Copiar BibTeX|复制 BibTeX|BibTeX をコピー|Copiar BibTeX|نسخ BibTeX
Copy RIS|Copier RIS|Copiar RIS|复制 RIS|RIS をコピー|Copiar RIS|نسخ RIS
Copy Quote|Copier la citation|Copiar cita|复制引文|引用をコピー|Copiar citação|نسخ الاقتباس
Save .bib / .ris…|Enregistrer .bib / .ris…|Guardar .bib / .ris…|保存 .bib / .ris…|.bib / .ris を保存…|Salvar .bib / .ris…|حفظ .bib / .ris…
Save Metadata|Enregistrer les métadonnées|Guardar metadatos|保存元数据|メタデータを保存|Salvar metadados|حفظ البيانات الوصفية
PDF metadata|Métadonnées PDF|Metadatos PDF|PDF 元数据|PDF メタデータ|Metadados do PDF|بيانات PDF الوصفية
Missing fields:|Champs manquants :|Campos faltantes:|缺失字段：|不足項目:|Campos ausentes:|حقول ناقصة:
Citation ready|Référence prête|Cita lista|引文已就绪|引用の準備完了|Referência pronta|المرجع جاهز
Enter a valid DOI first.|Saisissez d’abord un DOI valide.|Introduzca primero un DOI válido.|请先输入有效的 DOI。|先に有効な DOI を入力してください。|Informe primeiro um DOI válido.|أدخل معرّف DOI صالحًا أولاً.
Crossref error|Erreur Crossref|Error de Crossref|Crossref 错误|Crossref エラー|Erro do Crossref|خطأ Crossref
APA 7 reference copied to clipboard|Référence APA 7 copiée dans le presse-papiers|Referencia APA 7 copiada al portapapeles|APA 7 参考文献已复制到剪贴板|APA 7 参考文献をクリップボードにコピーしました|Referência APA 7 copiada para a área de transferência|تم نسخ مرجع APA 7 إلى الحافظة
BibTeX entry copied to clipboard|Entrée BibTeX copiée dans le presse-papiers|Registro BibTeX copiado al portapapeles|BibTeX 条目已复制到剪贴板|BibTeX エントリをクリップボードにコピーしました|Entrada BibTeX copiada para a área de transferência|تم نسخ إدخال BibTeX إلى الحافظة
RIS entry copied to clipboard|Entrée RIS copiée dans le presse-papiers|Registro RIS copiado al portapapeles|RIS 条目已复制到剪贴板|RIS エントリをクリップボードにコピーしました|Entrada RIS copiada para a área de transferência|تم نسخ إدخال RIS إلى الحافظة
In-text quote copied to clipboard|Citation dans le texte copiée|Cita en el texto copiada|文内引文已复制|文中引用をコピーしました|Citação no texto copiada|تم نسخ الاقتباس ضمن النص
Save Bibliography File|Enregistrer le fichier bibliographique|Guardar archivo bibliográfico|保存参考文献文件|参考文献ファイルを保存|Salvar arquivo bibliográfico|حفظ ملف المراجع
Citation metadata saved for this PDF|Métadonnées de citation enregistrées pour ce PDF|Metadatos bibliográficos guardados para este PDF|此 PDF 的引文元数据已保存|この PDF の書誌情報を保存しました|Metadados de citação salvos para este PDF|تم حفظ بيانات الاقتباس لهذا الملف
Citation quote copied to clipboard|Citation copiée dans le presse-papiers|Cita copiada al portapapeles|引文已复制到剪贴板|引用をクリップボードにコピーしました|Citação copiada para a área de transferência|تم نسخ الاقتباس إلى الحافظة
Edit Citation|Modifier la citation|Editar cita|编辑引文|引用を編集|Editar citação|تعديل الاقتباس
Workspace Sessions|Sessions d’espace de travail|Sesiones de trabajo|工作区会话|ワークスペースセッション|Sessões de trabalho|جلسات مساحة العمل
Workspace Sessions…|Sessions d’espace de travail…|Sesiones de trabajo…|工作区会话…|ワークスペースセッション…|Sessões de trabalho…|جلسات مساحة العمل…
Workspace Sessions (Tab Groups)|Sessions d’espace de travail (Groupes d’onglets)|Sesiones de trabajo (Grupos de pestañas)|工作区会话（标签页组）|ワークスペースセッション（タブグループ）|Sessões de trabalho (Grupos de abas)|جلسات مساحة العمل (مجموعات علامات التبويب)
Workspace Sessions (Tab Groups)…|Sessions d’espace de travail (Groupes d’onglets)…|Sesiones de trabajo (Grupos de pestañas)…|工作区会话（标签页组）…|ワークスペースセッション（タブグループ）…|Sessões de trabalho (Grupos de abas)…|جلسات مساحة العمل (مجموعات علامات التبويب)…
Quantoria • Workspace Sessions (Tab Groups)|Quantoria • Sessions d’espace de travail|Quantoria • Sesiones de trabajo|Quantoria • 工作区会话（标签页组）|Quantoria • ワークスペースセッション|Quantoria • Sessões de trabalho|Quantoria • جلسات مساحة العمل
Save open PDF tabs as a named workspace and reopen them all in one click|Enregistrer les onglets ouverts comme session et tout rouvrir en un clic|Guardar pestañas abiertas como sesión y reabrirlas con un clic|将打开的 PDF 标签页保存为工作区并一键重新打开|開いているタブをセッションとして保存しワンクリックで再開|Salvar abas abertas como sessão e reabrir tudo em um clique|حفظ علامات التبويب المفتوحة كجلسة عمل وإعادة فتحها بنقرة واحدة
Save Open Tabs as Workspace…|Enregistrer les onglets comme session…|Guardar pestañas como sesión…|将打开的标签页保存为工作区…|開いているタブをセッション保存…|Salvar abas como sessão…|حفظ علامات التبويب كجلسة عمل…
Save open tabs as workspace…|Enregistrer les onglets comme session…|Guardar pestañas como sesión…|将打开的标签页保存为工作区…|開いているタブをセッション保存…|Salvar abas como sessão…|حفظ علامات التبويب كجلسة عمل…
Manage workspace sessions…|Gérer les sessions de travail…|Administrar sesiones de trabajo…|管理工作区会话…|ワークスペースセッションを管理…|Gerenciar sessões de trabalho…|إدارة جلسات مساحة العمل…
Manage Workspace Sessions…|Gérer les sessions de travail…|Administrar sesiones de trabajo…|管理工作区会话…|ワークスペースセッションを管理…|Gerenciar sessões de trabalho…|إدارة جلسات مساحة العمل…
Save as Workspace Session|Enregistrer comme session|Guardar como sesión|保存为工作区会话|ワークスペースとして保存|Salvar como sessão|حفظ كجلسة عمل
Save Open Tabs|Enregistrer les onglets ouverts|Guardar pestañas abiertas|保存打开的标签页|開いているタブを保存|Salvar abas abertas|حفظ علامات التبويب المفتوحة
Workspace session not found.|Session d’espace de travail introuvable.|Sesión de trabajo no encontrada.|未找到工作区会话。|ワークスペースセッションが見つかりません。|Sessão de trabalho não encontrada.|لم يتم العثور على جلسة العمل.
Group and save all open PDF tabs with their current pages|Grouper et enregistrer tous les onglets PDF avec leurs pages actuelles|Agrupar y guardar todas las pestañas PDF con su página actual|将所有打开的 PDF 标签页连同当前页码分组保存|開いているすべてのタブを現在のページ付きで保存|Agrupar e salvar todas as abas PDF com suas páginas atuais|تجميع وحفظ جميع علامات تبويب PDF مع صفحاتها الحالية
Workspace Session|Session d’espace de travail|Sesión de trabajo|工作区会话|ワークスペースセッション|Sessão de trabalho|جلسة العمل
Session name:|Nom de la session :|Nombre de la sesión:|会话名称：|セッション名:|Nome da sessão:|اسم الجلسة:
E.g. Thesis Literature, Case File, Project Review…|Ex. Littérature de thèse, Dossier judiciaire…|Ej. Literatura de tesis, Expediente judicial…|例如：学位论文文献、案件卷宗、项目评审…|例: 修士論文文献、訴訟記録、プロジェクト…|Ex. Literatura da tese, Processo judicial…|مثال: مراجع الرسالة، ملف الدعوى، مراجعة المشروع…
Saved Workspace Sessions|Sessions enregistrées|Sesiones guardadas|已保存的工作区会话|保存済みセッション|Sessões salvas|جلسات العمل المحفوظة
Documents and Saved Pages in Session|Documents et pages enregistrées|Documentos y páginas guardadas|会话中的文档和已保存页码|セッション内の文書と保存ページ|Documentos e páginas salvas na sessão|المستندات والصفحات المحفوظة في الجلسة
Close other open PDF tabs when opening this session|Fermer les autres onglets PDF à l’ouverture|Cerrar otras pestañas PDF al abrir esta sesión|打开此会话时关闭其他 PDF 标签页|このセッションを開くときに他のタブを閉じる|Fechar outras abas PDF ao abrir esta sessão|إغلاق علامات تبويب PDF الأخرى عند فتح هذه الجلسة
Open Workspace Session|Ouvrir la session|Abrir sesión de trabajo|打开工作区会话|セッションを開く|Abrir sessão de trabalho|فتح جلسة العمل
Update with Open Tabs|Mettre à jour avec les onglets ouverts|Actualizar con pestañas abiertas|用当前标签页更新|現在のタブで更新|Atualizar com abas abertas|تحديث بعلامات التبويب المفتوحة
Rename|Renommer|Renombrar|重命名|名前変更|Renomear|إعادة تسمية
Rename Session|Renommer la session|Renombrar sesión|重命名会话|セッション名を変更|Renomear sessão|إعادة تسمية الجلسة
New name:|Nouveau nom :|Nuevo nombre:|新名称：|新しい名前:|Novo nome:|الاسم الجديد:
No saved workspace sessions yet.|Aucune session enregistrée pour l’instant.|Aún no hay sesiones guardadas.|尚无保存的工作区会话。|保存されたセッションはまだありません。|Nenhuma sessão salva ainda.|لا توجد جلسات عمل محفوظة بعد.
Please enter a name for the workspace session.|Veuillez saisir un nom pour la session.|Introduzca un nombre para la sesión.|请输入工作区会话名称。|セッション名を入力してください。|Informe um nome para a sessão de trabalho.|يرجى إدخال اسم لجلسة العمل.
Workspace session saved|Session enregistrée|Sesión guardada|工作区会话已保存|ワークスペースを保存しました|Sessão salva|تم حفظ جلسة العمل
Workspace session opened|Session ouverte|Sesión abierta|工作区会话已打开|ワークスペースを開きました|Sessão aberta|تم فتح جلسة العمل
There are no open PDF tabs to save.|Aucun onglet PDF ouvert à enregistrer.|No hay pestañas PDF abiertas para guardar.|没有可保存的已打开 PDF 标签页。|保存できる開いたタブがありません。|Não há abas PDF abertas para salvar.|لا توجد علامات تبويب PDF مفتوحة للحفظ.
Could not open the files in the workspace session.|Impossible d’ouvrir les fichiers de la session.|No se pudieron abrir los archivos de la sesión.|无法打开工作区会话中的文件。|セッション内のファイルを開けませんでした。|Não foi possível abrir os arquivos da sessão.|تعذّر فتح الملفات في جلسة العمل.
Dark / Light Theme|Thème sombre / clair|Tema oscuro / claro|深色 / 浅色主题|ダーク / ライトテーマ|Tema escuro / claro|السمة الداكنة / الفاتحة
Toggle light/dark theme immediately|Basculer instantanément entre thème clair et sombre|Alternar tema claro/oscuro al instante|立即切换浅色/深色主题|ライト/ダークテーマを即座に切り替え|Alternar tema claro/escuro imediatamente|تبديل السمة الفاتحة/الداكنة فورًا
Facing (2-Page) View|Vue double page|Vista de dos páginas|双页对开视图|見開き（2ページ）表示|Visualização em página dupla|عرض مزدوج (صفحتان)
Toggle two-page spread view|Activer ou désactiver la vue double page|Activar o desactivar vista de dos páginas|切换双页对开显示|2ページ見開き表示を切り替え|Alternar visualização em duas páginas|تبديل عرض الصفحتين المتقابلتين
Quick Translate Selection|Traduction rapide de la sélection|Traducción rápida de selección|快速翻译所选文本|選択テキストを即座に翻訳|Tradução rápida da seleção|ترجمة سريعة للتحديد
Open selected text in instant translation card (18 languages)|Ouvrir le texte sélectionné dans la carte de traduction (18 langues)|Abrir texto seleccionado en tarjeta de traducción (18 idiomas)|在即时翻译卡片中打开所选文本（18种语言）|選択テキストを即時翻訳カードで開く（18言語）|Abrir texto selecionado no cartão de tradução (18 idiomas)|فتح النص المحدد في بطاقة الترجمة الفورية (18 لغة)
Fit Width|Ajuster à la largeur|Ajustar al ancho|适合宽度|幅に合わせる|Ajustar à largura|ملاءمة العرض
Fit active PDF page to window width|Ajuster la page active à la largeur de la fenêtre|Ajustar página activa al ancho de ventana|使当前 PDF 页面适应窗口宽度|現在のページをウィンドウ幅に合わせる|Ajustar página ativa à largura da janela|ملاءمة صفحة PDF النشطة لعرض النافذة
Fit Page|Ajuster à la page|Ajustar a la página|适合整页|ページ全体に合わせる|Ajustar à página|ملاءمة الصفحة
Fit entire active PDF page inside view|Afficher la page active en entier dans la vue|Ajustar toda la página activa en la vista|完整显示当前 PDF 页面|現在のページ全体を表示枠に収める|Ajustar página inteira na visualização|ملاءمة صفحة PDF النشطة بالكامل داخل العرض
Search commands, tools, playbooks, or files… (table, translate, sign) • Esc: Close|Rechercher commandes, outils, workflows ou fichiers… (tableau, traduire, signer) • Échap : Fermer|Buscar comandos, herramientas, flujos o archivos… (tabla, traducir, firmar) • Esc: Cerrar|搜索命令、工具、工作流或文件…（表格、翻译、签名）• Esc: 关闭|コマンド、ツール、ワークフロー、ファイルを検索… • Esc: 閉じる|Pesquisar comandos, ferramentas ou arquivos… (tabela, traduzir, assinar) • Esc: Fechar|ابحث عن الأوامر أو الأدوات أو الملفات… • Esc: إغلاق
Swap languages|Inverser les langues|Intercambiar idiomas|交换语言|言語を入れ替え|Trocar idiomas|تبديل اللغات
Translation will appear here…|La traduction s’affichera ici…|La traducción aparecerá aquí…|翻译将显示在这里…|翻訳結果がここに表示されます…|A tradução aparecerá aqui…|ستظهر الترجمة هنا…
Add as Note|Ajouter comme note|Añadir como nota|添加为批注|注釈として追加|Adicionar como nota|إضافة كملاحظة
Translating…|Traduction en cours…|Traduciendo…|正在翻译…|翻訳中…|Traduzindo…|جارٍ الترجمة…
Copied|Copié|Copiado|已复制|コピーしました|Copiado|تم النسخ
TIP  Ctrl+K: Command Palette  •  Ctrl+O: Open  •  Ctrl+F: Find  •  Ctrl+P: Print  •  F4: Sidebar|ASTUCE  Ctrl+K : Palette  •  Ctrl+O : Ouvrir  •  Ctrl+F : Rechercher  •  Ctrl+P : Imprimer  •  F4 : Panneau|CONSEJO  Ctrl+K: Paleta  •  Ctrl+O: Abrir  •  Ctrl+F: Buscar  •  Ctrl+P: Imprimir  •  F4: Panel|提示  Ctrl+K: 命令面板  •  Ctrl+O: 打开  •  Ctrl+F: 查找  •  Ctrl+P: 打印  •  F4: 侧边栏|ヒント  Ctrl+K: パレット  •  Ctrl+O: 開く  •  Ctrl+F: 検索  •  Ctrl+P: 印刷  •  F4: サイドバー|DICA  Ctrl+K: Paleta  •  Ctrl+O: Abrir  •  Ctrl+F: Pesquisar  •  Ctrl+P: Imprimir  •  F4: Barra lateral|تلميح  Ctrl+K: لوحة الأوامر  •  Ctrl+O: فتح  •  Ctrl+F: بحث  •  Ctrl+P: طباعة  •  F4: الشريط الجانبي
Table title:|Titre du tableau :|Título de la tabla:|表格标题：|表タイトル:|Título da tabela:|عنوان الجدول:
Auto-detected table title (optional, editable)|Titre de tableau détecté automatiquement (modifiable)|Título de tabla detectado automáticamente (editable)|自动检测的表格标题（可选，可编辑）|自動検出された表タイトル（編集可）|Título de tabela detectado automaticamente (editável)|عنوان الجدول المكتشف تلقائيًا (قابل للتعديل)
Include table title in export|Inclure le titre du tableau lors de l’export|Incluir título de la tabla al exportar|导出时包含表格标题|書き出し時に表タイトルを含める|Incluir título da tabela ao exportar|تضمين عنوان الجدول عند التصدير
APA 7 / Ruled|APA 7 / Filets|APA 7 / Líneas|APA 7 / 三线表|APA 7 / 罫線表|APA 7 / Linhas|APA 7 / بأسطر أفقية
Grid|Grille|Cuadrícula|网格|グリッド|Grade|شبكة
Aligned|Aligné|Alineado|对齐|整列|Alinhado|محاذاة
Niche Playbooks…|Workflows spécialisés…|Flujos especializados…|专业工作流…|特化ワークフロー…|Fluxos especializados…|مسارات العمل التخصصية…
Save as Audio File…|Enregistrer en fichier audio…|Guardar como archivo de audio…|保存为音频文件…|音声ファイルとして保存…|Salvar como arquivo de áudio…|حفظ كملف صوتي…
words|mots|palabras|词|語|palavras|كلمة
points|points|puntos|要点|ポイント|pontos|نقطة
risks|risques|riesgos|风险|リスク|riscos|مخاطرة
Could not build briefing|Impossible de générer le briefing|No se pudo generar el resumen|无法生成简报|ブリーフィングを作成できませんでした|Não foi possível gerar o resumo|تعذّر إنشاء الملخص
Save Audio Briefing|Enregistrer le briefing audio|Guardar resumen de audio|保存语音简报|音声ブリーフィングを保存|Salvar resumo em áudio|حفظ الملخص الصوتي
Smart Table Extractor (Excel/CSV/JSON)…|Extracteur intelligent de tableaux (Excel/CSV/JSON)…|Extractor inteligente de tablas (Excel/CSV/JSON)…|智能表格提取器 (Excel/CSV/JSON)…|スマート表抽出 (Excel/CSV/JSON)…|Extrator inteligente de tabelas (Excel/CSV/JSON)…|مستخرج الجداول الذكي (Excel/CSV/JSON)…
Detect PDF tables, edit cells, and save as Excel/CSV/JSON|Détecter des tableaux PDF, modifier et exporter en Excel/CSV/JSON|Detectar tablas PDF, editar celdas y guardar en Excel/CSV/JSON|识别 PDF 表格、编辑单元格并保存为 Excel/CSV/JSON|PDF の表を検出・編集し Excel/CSV/JSON で保存|Detectar tabelas PDF, editar células e salvar como Excel/CSV/JSON|اكتشاف جداول PDF وتعديلها وحفظها كـ Excel/CSV/JSON
Quantoria • Smart Table Extractor|Quantoria • Extracteur intelligent de tableaux|Quantoria • Extractor inteligente de tablas|Quantoria • 智能表格提取器|Quantoria • スマート表抽出|Quantoria • Extrator inteligente de tabelas|Quantoria • مستخرج الجداول الذكي
No tables found.|Aucun tableau trouvé.|No se encontraron tablas.|未找到表格。|表が見つかりませんでした。|Nenhuma tabela encontrada.|لم يتم العثور على جداول.
No tables found to export.|Aucun tableau à exporter.|No hay tablas para exportar.|没有可导出的表格。|書き出す表がありません。|Nenhuma tabela para exportar.|لا توجد جداول للتصدير.
Save Excel (.xlsx)…|Enregistrer Excel (.xlsx)…|Guardar Excel (.xlsx)…|保存 Excel (.xlsx)…|Excel (.xlsx) を保存…|Salvar Excel (.xlsx)…|حفظ Excel (.xlsx)…
Save CSV…|Enregistrer CSV…|Guardar CSV…|保存 CSV…|CSV を保存…|Salvar CSV…|حفظ CSV…
Save JSON…|Enregistrer JSON…|Guardar JSON…|保存 JSON…|JSON を保存…|Salvar JSON…|حفظ JSON…
Save Tables|Enregistrer les tableaux|Guardar tablas|保存表格|表を保存|Salvar tabelas|حفظ الجداول
Table → Excel/JSON…|Tableau → Excel/JSON…|Tabla → Excel/JSON…|表格 → Excel/JSON…|表 → Excel/JSON…|Tabela → Excel/JSON…|جدول ← Excel/JSON…
Watch Folder Automation…|Automatisation du dossier surveillé…|Automatización de carpeta vigilada…|监控文件夹自动化…|監視フォルダー自動化…|Automação de pasta monitorada…|أتمتة المجلد المراقب…
Automatically redact, compress, and archive PDFs dropped into a folder|Biffer, compresser et archiver automatiquement les PDF déposés|Redactar, comprimir y archivar automáticamente los PDF depositados|自动对放入文件夹的 PDF 进行脱敏、压缩并归档|フォルダー内の PDF を自動で墨消し・圧縮・アーカイブ|Ocultar dados, comprimir e arquivar PDFs automaticamente|تنقيح وضغط وأرشفة ملفات PDF الموضوعة تلقائيًا
Quantoria • Watch Folder Automation|Quantoria • Automatisation du dossier surveillé|Quantoria • Automatización de carpeta vigilada|Quantoria • 监控文件夹自动化|Quantoria • 監視フォルダー自動化|Quantoria • Automação de pasta monitorada|Quantoria • أتمتة المجلد المراقب
Inbox Folder:|Dossier d’entrée :|Carpeta de entrada:|收件箱文件夹：|受信フォルダー:|Pasta de entrada:|مجلد الوارد:
Output Folder:|Dossier de sortie :|Carpeta de salida:|输出文件夹：|出力フォルダー:|Pasta de saída:|مجلد الإخراج:
Browse…|Parcourir…|Examinar…|浏览…|参照…|Procurar…|استعراض…
Automated Pipeline Actions|Actions du flux automatisé|Acciones de flujo automatizado|自动化流水线操作|自動パイプライン処理|Ações de fluxo automatizado|إجراءات المسار التلقائي
Watch Interval:|Intervalle de surveillance :|Intervalo de vigilancia:|监控间隔：|監視間隔:|Intervalo de monitoramento:|فترة المراقبة:
Save order|Enregistrer l’ordre|Guardar orden|保存顺序|順序を保存|Salvar ordem|حفظ الترتيب
Insert blank page before|Insérer une page vierge avant|Insertar página en blanco antes|在之前插入空白页|前に空白ページを挿入|Inserir página em branco antes|إدراج صفحة فارغة قبل
Insert blank page after|Insérer une page vierge après|Insertar página en blanco después|在之后插入空白页|後に空白ページを挿入|Inserir página em branco depois|إدراج صفحة فارغة بعد
Insert pages from another PDF…|Insérer des pages d’un autre PDF…|Insertar páginas desde otro PDF…|从其他 PDF 插入页面…|別の PDF からページを挿入…|Inserir páginas de outro PDF…|إدراج صفحات من PDF آخر…
Duplicate page|Dupliquer la page|Duplicar página|复制页面|ページを複製|Duplicar página|تكرار الصفحة
Delete page|Supprimer la page|Eliminar página|删除页面|ページを削除|Excluir página|حذف الصفحة
Delete selected pages|Supprimer les pages sélectionnées|Eliminar páginas seleccionadas|删除所选页面|選択したページを削除|Excluir páginas selecionadas|حذف الصفحات المحددة
Page organizer…|Organiseur de pages…|Organizador de páginas…|页面整理器…|ページ整理…|Organizador de páginas…|منظم الصفحات…
Open in split view|Ouvrir en vue scindée|Abrir en vista dividida|在分屏视图中打开|分割表示で開く|Abrir em exibição dividida|فتح في العرض المنقسم
pages selected|pages sélectionnées|páginas seleccionadas|页已选择|ページ選択中|páginas selecionadas|صفحات محددة
Save dragged page order|Enregistrer le nouvel ordre des pages|Guardar el nuevo orden de páginas|保存拖动后的页面顺序|ドラッグしたページ順序を保存|Salvar nova ordem das páginas|حفظ ترتيب الصفحات الجديد
Save pages (save reordered pages or Save As)|Enregistrer les pages (ordre modifié ou Enregistrer sous)|Guardar páginas (orden modificado o Guardar como)|保存页面（保存重排或另存为）|ページを保存（並べ替え保存または名前を付けて保存）|Salvar páginas (salvar ordem ou Salvar como)|حفظ الصفحات (حفظ الترتيب أو حفظ باسم)
Cannot delete all pages in the document.|Impossible de supprimer toutes les pages du document.|No se pueden eliminar todas las páginas del documento.|无法删除文档中的所有页面。|文書内のすべてのページを削除することはできません。|Não é possível excluir todas as páginas do documento.|لا يمكن حذف جميع صفحات المستند.
Print Settings|Paramètres d’impression|Configuración de impresión|打印设置|印刷設定|Configurações de impressão|إعدادات الطباعة
Printer|Imprimante|Impresora|打印机|プリンター|Impressora|الطابعة
Printer Properties|Propriétés de l’imprimante|Propiedades de la impresora|打印机属性|プリンターのプロパティ|Propriedades da impressora|خصائص الطابعة
Copies:|Copies :|Copias:|份数：|部数:|Cópias:|النسخ:
Collate|Assembler|Intercalar|逐份打印|部単位で印刷|Agrupar|ترتيب النسخ
Pages to Print|Pages à imprimer|Páginas para imprimir|要打印的页面|印刷するページ|Páginas a imprimir|الصفحات المراد طباعتها
Custom range:|Plage personnalisée :|Intervalo personalizado:|自定义范围：|ページ範囲:|Intervalo personalizado:|نطاق مخصص:
e.g. 1, 3-5|ex. 1, 3-5|p. ej. 1, 3-5|例如：1, 3-5|例: 1, 3-5|ex.: 1, 3-5|مثال: 1, 3-5
Subset:|Sous-ensemble :|Subconjunto:|子集：|対象:|Subconjunto:|المجموعة الفرعية:
Odd pages only|Pages impaires uniquement|Solo páginas impares|仅奇数页|奇数ページのみ|Apenas páginas ímpares|الصفحات الفردية فقط
Even pages only|Pages paires uniquement|Solo páginas pares|仅偶数页|偶数ページのみ|Apenas páginas pares|الصفحات الزوجية فقط
Print in reverse order|Imprimer en ordre inverse|Imprimir en orden inverso|逆序打印|逆順で印刷|Imprimir em ordem inversa|الطباعة بترتيب عكسي
Page Layout and Quality|Mise en page et qualité|Diseño de página y calidad|页面布局与质量|ページレイアウトと品質|Layout da página e qualidade|تخطيط الصفحة والجودة
Scaling:|Mise à l’échelle :|Escala:|缩放：|拡大/縮小:|Dimensionamento:|التحجيم:
Fit to page|Ajuster à la page|Ajustar a la página|适合页面|ページに合わせる|Ajustar à página|ملاءمة الصفحة
Actual size (100%)|Taille réelle (100 %)|Tamaño real (100 %)|实际大小 (100%)|実際のサイズ (100%)|Tamanho real (100%)|الحجم الفعلي (100%)
Shrink oversized pages|Réduire les pages trop grandes|Reducir páginas grandes|缩小过大页面|大きすぎるページを縮小|Reduzir páginas grandes|تصغير الصفحات الكبيرة
Orientation:|Orientation :|Orientación:|方向：|印刷の向き:|Orientação:|الاتجاه:
Auto (Match page)|Automatique (Selon la page)|Automática (Según página)|自动（匹配页面）|自動（ページに合わせる）|Automática (Por página)|تلقائي (حسب الصفحة)
Portrait|Portrait|Vertical|纵向|縦|Retrato|عمودي
Landscape|Paysage|Horizontal|横向|横|Paisagem|أفقي
Color|Couleur|Color|彩色|カラー|Colorido|ملون
Black & White (Grayscale)|Noir et blanc (Niveaux de gris)|Blanco y negro (Escala de grises)|黑白（灰度）|白黒（グレースケール）|Preto e branco (Tons de cinza)|أبيض وأسود (تدرج رمادي)
Grayscale|Niveaux de gris|Escala de grises|灰度|グレースケール|Tons de cinza|تدرج رمادي
Two-sided:|Recto verso :|Doble cara:|双面打印：|両面印刷:|Frente e verso:|على الوجهين:
One-sided|Recto simple|Una cara|单面|片面|Um lado|وجه واحد
Two-sided (Long edge)|Recto verso (Bord long)|Doble cara (Borde largo)|双面（长边翻转）|両面（長辺とじ）|Frente e verso (Borda longa)|على الوجهين (الحافة الطويلة)
Two-sided (Short edge)|Recto verso (Bord court)|Doble cara (Borde corto)|双面（短边翻转）|両面（短辺とじ）|Frente e verso (Borda curta)|على الوجهين (الحافة القصيرة)
Quality:|Qualité :|Calidad:|质量：|品質:|Qualidade:|الجودة:
High (300 DPI)|Élevée (300 DPI)|Alta (300 DPI)|高 (300 DPI)|高画質 (300 DPI)|Alta (300 DPI)|عالية (300 DPI)
Standard (200 DPI)|Standard (200 DPI)|Estándar (200 DPI)|标准 (200 DPI)|標準 (200 DPI)|Padrão (200 DPI)|قياسية (200 DPI)
Draft (150 DPI)|Brouillon (150 DPI)|Borrador (150 DPI)|草稿 (150 DPI)|ドラフト (150 DPI)|Rascunho (150 DPI)|مسودة (150 DPI)
‹ Previous|‹ Précédent|‹ Anterior|‹ 上一页|‹ 前へ|‹ Anterior|‹ السابق
Next ›|Suivant ›|Siguiente ›|下一页 ›|次へ ›|Próximo ›|التالي ›
No available printer found on the system.|Aucune imprimante disponible sur le système.|No se encontró ninguna impresora disponible en el sistema.|系统中未找到可用打印机。|利用可能なプリンターが見つかりません。|Nenhuma impressora disponível encontrada no sistema.|لم يتم العثور على طابعة متاحة في النظام.
Enter a valid page range|Saisissez une plage de pages valide|Introduzca un intervalo de páginas válido|请输入有效的页面范围|有効なページ範囲を入力してください|Digite um intervalo de páginas válido|أدخل نطاق صفحات صالحًا
All pages ({n})|Toutes les pages ({n})|Todas las páginas ({n})|全部页面 ({n})|すべてのページ ({n})|Todas as páginas ({n})|جميع الصفحات ({n})
Current page ({n})|Page actuelle ({n})|Página actual ({n})|当前页 ({n})|現在のページ ({n})|Página atual ({n})|الصفحة الحالية ({n})
{n} page(s) will be printed.|{n} page(s) seront imprimées.|Se imprimirán {n} página(s).|将打印 {n} 页。|{n} ページ印刷されます。|{n} página(s) serão impressas.|ستتم طباعة {n} صفحة.
Printing|Impression|Imprimiendo|正在打印|印刷中|Imprimindo|جارٍ الطباعة
Sending pages to printer…|Envoi des pages à l’imprimante…|Enviando páginas a la impresora…|正在将页面发送到打印机…|ページをプリンターに送信しています…|Enviando páginas para a impressora…|جارٍ إرسال الصفحات إلى الطابعة…
Quantoria PDF Studio Pro — License|Quantoria PDF Studio Pro — Licence|Quantoria PDF Studio Pro — Licencia|Quantoria PDF Studio Pro — 许可证|Quantoria PDF Studio Pro — ライセンス|Quantoria PDF Studio Pro — Licença|Quantoria PDF Studio Pro — الترخيص
GNU AGPL-3.0-or-later • All features free and open source|GNU AGPL-3.0-or-later • Toutes les fonctionnalités gratuites et open source|GNU AGPL-3.0-or-later • Todas las funciones gratuitas y de código abierto|GNU AGPL-3.0-or-later • 所有功能免费且开源|GNU AGPL-3.0-or-later • すべての機能が無料でオープンソース|GNU AGPL-3.0-or-later • Todos os recursos gratuitos e de código aberto|GNU AGPL-3.0-or-later • جميع الميزات مجانية ومفتوحة المصدر
Quantoria PDF Studio Pro is free and open-source software (GNU AGPL-3.0-or-later). All PDF editing, OCR, conversion, form, and local tools are available with no fees, trial limits, or license locks.|Quantoria PDF Studio Pro est un logiciel libre et open source (GNU AGPL-3.0-or-later). Tous les outils locaux d’édition PDF, d’OCR, de conversion et de formulaires sont disponibles sans frais, période d’essai ni verrouillage de licence.|Quantoria PDF Studio Pro es software libre y de código abierto (GNU AGPL-3.0-or-later). Todas las herramientas locales de edición PDF, OCR, conversión y formularios están disponibles sin costes, límites de prueba ni bloqueos de licencia.|Quantoria PDF Studio Pro 是自由开源软件（GNU AGPL-3.0-or-later）。所有 PDF 编辑、OCR、转换、表单和本地工具均无费用、无试用限制且无许可证锁定。|Quantoria PDF Studio Pro は自由でオープンソースのソフトウェア（GNU AGPL-3.0-or-later）です。PDF 編集、OCR、変換、フォーム、その他のローカルツールはすべて料金・試用制限・ライセンスロックなしで利用できます。|O Quantoria PDF Studio Pro é um software livre e de código aberto (GNU AGPL-3.0-or-later). Todas as ferramentas locais de edição de PDF, OCR, conversão e formulários estão disponíveis sem taxas, limites de teste ou bloqueios de licença.|برنامج Quantoria PDF Studio Pro حر ومفتوح المصدر (GNU AGPL-3.0-or-later). تتوفر جميع أدوات تحرير PDF والتعرف الضوئي والتحويل والنماذج والأدوات المحلية بدون رسوم أو قيود تجريبية أو أقفال ترخيص.
This printer does not support duplex printing.|Cette imprimante ne prend pas en charge l’impression recto verso.|Esta impresora no admite la impresión a doble cara.|此打印机不支持双面打印。|このプリンターは両面印刷に対応していません。|Esta impressora não suporta impressão frente e verso.|لا تدعم هذه الطابعة الطباعة على الوجهين.
Apply Redactions|Appliquer les biffures|Aplicar censuras|应用密文擦除|墨消しを適用|Aplicar ocultações|تطبيق التنقيحات
Marked Areas|Zones marquées|Áreas marcadas|已标记区域|マーク済み範囲|Áreas marcadas|المناطق المحددة
Preview mode (show black mask on document)|Mode aperçu (afficher le masque noir sur le document)|Modo vista previa (mostrar máscara negra en el documento)|预览模式（在文档上显示黑色遮罩）|プレビューモード（文書上に黒マスクを表示）|Modo de pré-visualização (mostrar máscara preta no documento)|وضع المعاينة (عرض قناع أسود على المستند)
Create a new safe copy (source file is preserved)|Créer une nouvelle copie sécurisée (le fichier source est conservé)|Crear una nueva copia segura (se conserva el archivo original)|创建新的安全副本（保留源文件）|新しい安全なコピーを作成（元ファイルは保持）|Criar uma nova cópia segura (o ficheiro original é preservado)|إنشاء نسخة آمنة جديدة (مع الاحتفاظ بالملف الأصلي)
Overwrite existing PDF file (irreversible)|Écraser le fichier PDF existant (irréversible)|Sobrescribir el archivo PDF existente (irreversible)|覆盖现有 PDF 文件（不可逆）|既存の PDF ファイルを上書き（元に戻せません）|Substituir o ficheiro PDF existente (irreversível)|الكتابة فوق ملف PDF الحالي (لا يمكن التراجع)
Verify irreversibility with independent engines after applying|Vérifier l’irréversibilité avec des moteurs indépendants après application|Verificar la irreversibilidad con motores independientes tras aplicar|应用后使用独立引擎验证不可逆性|適用後に独立エンジンで復元不可を検証|Verificar a irreversibilidade com motores independentes após aplicar|التحقق من عدم القابلية للاسترجاع بمحركات مستقلة بعد التطبيق
Toggle redaction preview|Activer/désactiver l’aperçu des biffures|Alternar vista previa de censura|切换密文预览|墨消しプレビューの切替|Alternar pré-visualização de ocultação|تبديل معاينة التنقيح
Apply marked redactions…|Appliquer les biffures marquées…|Aplicar censuras marcadas…|应用已标记的密文…|マーク済み墨消しを適用…|Aplicar ocultações marcadas…|تطبيق التنقيحات المحددة…
Clear redaction marks|Effacer les marques de biffure|Limpiar marcas de censura|清除密文标记|墨消しマークをクリア|Limpar marcas de ocultação|مسح علامات التنقيح
Redaction marked|Biffure marquée|Censura marcada|已标记密文|墨消しをマークしました|Ocultação marcada|تم تحديد التنقيح
Safe redacted copy created|Copie sécurisée biffée créée|Copia segura censurada creada|已创建安全脱敏副本|安全な墨消しコピーを作成しました|Cópia segura ocultada criada|تم إنشاء نسخة آمنة منقّحة
Save Target|Cible d’enregistrement|Destino de guardado|保存目标|保存先|Destino de gravação|وجهة الحفظ
Which file should be updated?|Quel fichier doit être mis à jour ?|¿Qué archivo debe actualizarse?|要更新哪个文件？|どのファイルを更新しますか？|Que ficheiro deve ser atualizado?|أي ملف يجب تحديثه؟
Create a safe new copy (source file is preserved)|Créer une nouvelle copie sécurisée (le fichier source est conservé)|Crear una nueva copia segura (se conserva el archivo original)|创建安全的副本（保留源文件）|安全な新しいコピーを作成（元ファイルは保持）|Criar uma nova cópia segura (o ficheiro original é preservado)|إنشاء نسخة آمنة جديدة (مع الاحتفاظ بالملف الأصلي)
Back up source and update existing file|Sauvegarder la source et mettre à jour le fichier existant|Hacer copia de seguridad y actualizar el archivo existente|备份源文件并更新现有文件|元ファイルをバックアップして既存ファイルを更新|Fazer cópia de segurança e atualizar o ficheiro existente|نسخ الملف الأصلي احتياطيًا وتحديث الملف الحالي
Overwrite existing file (no backup)|Écraser le fichier existant (sans sauvegarde)|Sobrescribir el archivo existente (sin copia de seguridad)|覆盖现有文件（无备份）|既存ファイルを上書き（バックアップなし）|Substituir o ficheiro existente (sem cópia de segurança)|الكتابة فوق الملف الحالي (بدون نسخة احتياطية)
Source file preserved|Fichier source préservé|Archivo original conservado|已保留源文件|元ファイルは保持されました|Ficheiro original preservado|تم الحفاظ على الملف الأصلي
Backup copy preserved|Copie de sauvegarde préservée|Copia de seguridad conservada|已保留备份副本|バックアップコピーは保持されました|Cópia de segurança preservada|تم الحفاظ على النسخة الاحتياطية
Restore from backup…|Restaurer depuis une sauvegarde…|Restaurar desde copia de seguridad…|从备份恢复…|バックアップから復元…|Restaurar a partir de cópia de segurança…|الاستعادة من نسخة احتياطية…
Backup restore|Restauration de sauvegarde|Restauración de copia de seguridad|备份恢复|バックアップの復元|Restauro de cópia de segurança|استعادة النسخة الاحتياطية
Select backup|Sélectionner une sauvegarde|Seleccionar copia de seguridad|选择备份|バックアップを選択|Selecionar cópia de segurança|اختر النسخة الاحتياطية
Undone|Annulé|Deshecho|已撤销|元に戻しました|Desfeito|تم التراجع
Redone|Rétabli|Rehecho|已重做|やり直しました|Refeito|تمت الإعادة
Open / View…|Ouvrir / Afficher…|Abrir / Ver…|打开 / 查看…|開く / 表示…|Abrir / Ver…|فتح / عرض…
Author|Auteur|Autor|作者|作成者|Autor|المؤلف
Note content|Contenu de la note|Contenido de la nota|批注内容|メモの内容|Conteúdo da nota|محتوى الملاحظة
processing…|en cours de traitement…|procesando…|正在处理…|処理中…|processando…|جارٍ المعالجة…
Another operation is in progress…|Une autre opération est en cours…|Hay otra operación en curso…|另一项操作正在进行中…|別の処理を実行中です…|Outra operação está em andamento…|هناك عملية أخرى قيد التنفيذ…
Flatten interactive form fields (browser compatibility)|Aplatir les champs de formulaire interactifs (compatibilité navigateur)|Aplanar los campos de formulario interactivos (compatibilidad con navegadores)|展平交互式表单字段（浏览器兼容性）|対話型フォームフィールドをフラット化（ブラウザー互換性）|Achatar campos de formulário interativos (compatibilidade com navegadores)|تسطيح حقول النموذج التفاعلية (توافق المتصفح)
Some browser viewers may hide the interactive form layer in open-password PDFs; flattening embeds values permanently on the page.|Certains visualiseurs de navigateur peuvent masquer la couche de formulaire interactif dans les PDF protégés par mot de passe d’ouverture ; l’aplatissement intègre définitivement les valeurs dans la page.|Algunos visores de navegador pueden ocultar la capa de formulario interactivo en los PDF con contraseña de apertura; el aplanado incrusta los valores permanentemente en la página.|某些浏览器查看器可能会在带打开密码的 PDF 中隐藏交互式表单层；展平会将值永久嵌入页面。|一部のブラウザービューアーでは、閲覧パスワード付き PDF の対話型フォームレイヤーが非表示になる場合があります。フラット化すると値がページに恒久的に埋め込まれます。|Alguns visualizadores de navegador podem ocultar a camada de formulário interativo em PDFs com senha de abertura; o achatamento incorpora os valores permanentemente na página.|قد تُخفي بعض عارضات المتصفح طبقة النموذج التفاعلية في ملفات PDF المحمية بكلمة مرور للفتح؛ يؤدي التسطيح إلى تضمين القيم بشكل دائم في الصفحة.
This document contains a dynamic XFA form. XFA forms are not supported in Quantoria and cannot be filled.|Ce document contient un formulaire XFA dynamique. Les formulaires XFA ne sont pas pris en charge dans Quantoria et ne peuvent pas être remplis.|Este documento contiene un formulario XFA dinámico. Los formularios XFA no son compatibles con Quantoria y no se pueden rellenar.|此文档包含动态 XFA 表单。Quantoria 不支持 XFA 表单，无法填写。|この文書には動的 XFA フォームが含まれています。XFA フォームは Quantoria ではサポートされておらず、入力できません。|Este documento contém um formulário XFA dinâmico. Formulários XFA não são compatíveis com o Quantoria e não podem ser preenchidos.|يحتوي هذا المستند على نموذج XFA ديناميكي. نماذج XFA غير مدعومة في Quantoria ولا يمكن تعبئتها.
This document contains a hybrid XFA layer. Changes are written only to the standard form layer; XFA XML data is not updated.|Ce document contient une couche XFA hybride. Les modifications sont écrites uniquement dans la couche de formulaire standard ; les données XML XFA ne sont pas mises à jour.|Este documento contiene una capa XFA híbrida. Los cambios se escriben solo en la capa de formulario estándar; los datos XML XFA no se actualizan.|此文档包含混合 XFA 层。更改仅写入标准表单层；不会更新 XFA XML 数据。|この文書にはハイブリッド XFA レイヤーが含まれています。変更は標準フォームレイヤーにのみ書き込まれ、XFA XML データは更新されません。|Este documento contém uma camada XFA híbrida. As alterações são gravadas apenas na camada de formulário padrão; os dados XML XFA não são atualizados.|يحتوي هذا المستند على طبقة XFA هجينة. تُكتب التغييرات في طبقة النموذج القياسية فقط ولا يتم تحديث بيانات XFA XML.
Auto-calculated fields detected (not executed — verify manually)|Champs calculés automatiquement détectés (non exécutés — vérifier manuellement)|Campos calculados automáticamente detectados (no ejecutados — verificar manualmente)|检测到自动计算字段（未执行 — 请手动核对）|自動計算フィールドが検出されました（実行されません — 手動で確認してください）|Campos calculados automaticamente detectados (não executados — verifique manualmente)|تم اكتشاف حقول محسوبة تلقائياً (لا تُنفّذ — يرجى التحقق يدوياً)
Embedded PDF JavaScript scripts were found in this document; they are not executed for security and scope reasons.|Des scripts JavaScript PDF intégrés ont été trouvés dans ce document ; ils ne sont pas exécutés pour des raisons de sécurité et de portée.|Se encontraron scripts JavaScript PDF incrustados en este documento; no se ejecutan por motivos de seguridad y alcance.|此文档中检测到嵌入的 PDF JavaScript 脚本；出于安全与范围考虑，不会执行。|この文書に埋め込まれた PDF JavaScript スクリプトが見つかりました。安全性と対象範囲のため実行されません。|Scripts JavaScript PDF incorporados foram encontrados neste documento; eles não são executados por motivos de segurança e escopo.|تم العثور على نصوص JavaScript مدمجة داخل PDF في هذا المستند؛ لا يتم تنفيذها لأسباب أمنية ولحدود النطاق.
Auto-calculated (verify manually)|Calcul automatique (vérifier manuellement)|Cálculo automático (verificar manualmente)|自动计算（请手动核对）|自動計算（手動確認）|Cálculo automático (verificar manualmente)|حساب تلقائي (تحقق يدوياً)
This field has a PDF calculation script; Quantoria does not execute it, so verify the value manually.|Ce champ contient un script de calcul PDF ; Quantoria ne l’exécute pas, vérifiez la valeur manuellement.|Este campo tiene un script de cálculo PDF; Quantoria no lo ejecuta, verifique el valor manualmente.|此字段包含 PDF 计算脚本；Quantoria 不会执行它，请手动核对值。|このフィールドには PDF 計算スクリプトがあります。Quantoria は実行しないため、値を手動で確認してください。|Este campo possui um script de cálculo PDF; o Quantoria não o executa, verifique o valor manualmente.|يحتوي هذا الحقل على نص حسابي داخل PDF؛ لا ينفذه Quantoria، لذا تحقق من القيمة يدوياً.
Dynamic XFA form detected. XFA templates and embedded PDF JavaScript are not supported in Quantoria.|Formulaire XFA dynamique détecté. Les modèles XFA et le JavaScript PDF intégré ne sont pas pris en charge dans Quantoria.|Formulario XFA dinámico detectado. Las plantillas XFA y el JavaScript PDF incrustado no son compatibles con Quantoria.|检测到动态 XFA 表单。Quantoria 不支持 XFA 模板和嵌入的 PDF JavaScript。|動的 XFA フォームが検出されました。XFA テンプレートおよび埋め込み PDF JavaScript は Quantoria ではサポートされていません。|Formulário XFA dinâmico detectado. Modelos XFA e JavaScript PDF incorporado não são compatíveis com o Quantoria.|تم اكتشاف نموذج XFA ديناميكي. قوالب XFA ونصوص JavaScript المدمجة غير مدعومة في Quantoria.
Dynamic XFA form detected (unsupported)|Formulaire XFA dynamique détecté (non pris en charge)|Formulario XFA dinámico detectado (no compatible)|检测到动态 XFA 表单（不支持）|動的 XFA フォームを検出（非対応）|Formulário XFA dinâmico detectado (não compatível)|تم اكتشاف نموذج XFA ديناميكي (غير مدعوم)
Hybrid XFA layer (XFA XML not updated)|Couche XFA hybride (XML XFA non mis à jour)|Capa XFA híbrida (XML XFA no actualizado)|混合 XFA 层（不更新 XFA XML）|ハイブリッド XFA レイヤー（XFA XML は未更新）|Camada XFA híbrida (XML XFA não atualizado)|طبقة XFA هجينة (لا يُحدّث XFA XML)
Auto-calculated form fields (not executed)|Champs de formulaire calculés automatiquement (non exécutés)|Campos de formulario calculados automáticamente (no ejecutados)|自动计算表单字段（未执行）|自動計算フォームフィールド（非実行）|Campos de formulário calculados automaticamente (não executados)|حقول نموذج محسوبة تلقائياً (لا تُنفّذ)
Embedded PDF JavaScript script (not executed)|Script JavaScript PDF intégré (non exécuté)|Script JavaScript PDF incrustado (no ejecutado)|嵌入的 PDF JavaScript 脚本（未执行）|埋め込み PDF JavaScript スクリプト（非実行）|Script JavaScript PDF incorporado (não executado)|نص JavaScript مدمج داخل PDF (لا يُنفّذ)
This tool creates and verifies cryptographic certificate-based digital signatures (PAdES); visual PNG/JPEG signatures are not cryptographic.|Cet outil crée et vérifie des signatures numériques cryptographiques par certificat (PAdES) ; les signatures visuelles PNG/JPEG ne sont pas cryptographiques.|Esta herramienta crea y verifica firmas digitales criptográficas basadas en certificados (PAdES); las firmas visuales PNG/JPEG no son criptográficas.|此工具创建并验证基于证书的加密数字签名（PAdES）；可视 PNG/JPEG 签名不具加密效力。|このツールは証明書ベースの暗号学的デジタル署名（PAdES）を作成・検証します。画像（PNG/JPEG）署名は暗号学的ではありません。|Esta ferramenta cria e verifica assinaturas digitais criptográficas baseadas em certificado (PAdES); assinaturas visuais PNG/JPEG não são criptográficas.|تُنشئ هذه الأداة وتتحقق من التوقيعات الرقمية التشفيرية المستندة إلى الشهادات (PAdES)؛ التوقيعات المرئية PNG/JPEG ليست تشفيرية.
Select CRL (offline)…|Sélectionner une CRL (hors ligne)…|Seleccionar CRL (sin conexión)…|选择 CRL（离线）…|CRL を選択（オフライン）…|Selecionar CRL (offline)…|اختيار CRL (دون اتصال)…
No CRL selected (you can add a local CRL for offline revocation checking).|Aucune CRL sélectionnée (vous pouvez ajouter une CRL locale pour la vérification hors ligne).|No se seleccionó CRL (puede añadir una CRL local para la verificación sin conexión).|未选择 CRL（可添加本地 CRL 进行离线吊销检查）。|CRL 未選択（オフライン失効確認用にローカル CRL を追加できます）。|Nenhuma CRL selecionada (adicione uma CRL local para verificação offline).|لم يتم اختيار CRL (يمكنك إضافة CRL محلي للتحقق دون اتصال).
Local CRL files|Fichiers CRL locaux|Archivos CRL locales|本地 CRL 文件|ローカル CRL ファイル|Arquivos CRL locais|ملفات CRL المحلية
Trusted (verified against selected roots)|Approuvé (vérifié avec les racines sélectionnées)|De confianza (verificado con las raíces seleccionadas)|受信任（已通过所选根证书验证）|信頼済み（選択したルートで検証済み）|Confiável (verificado com as raízes selecionadas)|موثوق (تم التحقق مقابل الجذور المختارة)
REVOKED CERTIFICATE|CERTIFICAT RÉVOQUÉ|CERTIFICADO REVOCADO|已吊销证书|失効した証明書|CERTIFICADO REVOGADO|شهادة ملغاة
Unverifiable (no trust root selected)|Non vérifiable (aucune racine de confiance sélectionnée)|No verificable (no se seleccionó raíz de confianza)|无法验证（未选择信任根）|検証不可（信頼ルート未選択）|Não verificável (nenhuma raiz de confiança selecionada)|تعذر التحقق (لم يُختر جذر ثقة)
Untrusted (did not match selected roots or expired)|Non approuvé (ne correspond pas aux racines ou expiré)|No confiable (no coincide con las raíces o caducado)|不受信任（与所选根不匹配或已过期）|信頼されていません（選択ルート不一致または期限切れ）|Não confiável (não corresponde às raízes ou expirado)|غير موثوق (لا يطابق الجذور أو منتهي الصلاحية)
REVOKED (local/DSS CRL)|RÉVOQUÉ (CRL locale/DSS)|REVOCADO (CRL local/DSS)|已吊销（本地/DSS CRL）|失効（ローカル/DSS CRL）|REVOGADO (CRL local/DSS)|ملغى (CRL محلي/DSS)
Not revoked (verified via offline CRL/DSS)|Non révoqué (vérifié via CRL/DSS hors ligne)|No revocado (verificado por CRL/DSS sin conexión)|未吊销（已通过离线 CRL/DSS 验证）|未失効（オフライン CRL/DSS で検証済み）|Não revogado (verificado por CRL/DSS offline)|غير ملغى (تم التحقق عبر CRL/DSS دون اتصال)
Unverifiable (offline; no OCSP/CRL data)|Non vérifiable (hors ligne ; aucune donnée OCSP/CRL)|No verificable (sin conexión; sin datos OCSP/CRL)|无法验证（离线；无 OCSP/CRL 数据）|検証不可（オフライン・OCSP/CRL データなし）|Não verificável (offline; sem dados OCSP/CRL)|تعذر التحقق (دون اتصال؛ لا تتوفر بيانات OCSP/CRL)
No changes|Aucune modification|Sin cambios|无更改|変更なし|Sem alterações|لا توجد تغييرات
Allowed addition (e.g. form fill)|Ajout autorisé (ex. remplissage de formulaire)|Adición permitida (p. ej. relleno de formulario)|允许的添加（如填写表单）|許可された追加（例：フォーム入力）|Adição permitida (ex.: preenchimento de formulário)|إضافة مسموح بها (مثل تعبئة نموذج)
Disallowed post-signature change (DocMDP violation)|Modification non autorisée après signature (violation DocMDP)|Cambio no permitido tras la firma (infracción DocMDP)|签名后不允许的修改（违反 DocMDP）|署名後の不許可変更（DocMDP 違反）|Alteração não permitida após assinatura (violação DocMDP)|تغيير غير مسموح به بعد التوقيع (مخالفة DocMDP)
TAMPERED — document was modified after signing|ALTÉRÉ — document modifié après signature|ALTERADO — documento modificado tras la firma|已被篡改 — 文档在签名后被修改|改ざん — 署名後に文書が変更されました|ADULTERADO — documento alterado após assinatura|تم التلاعب — تم تعديل المستند بعد التوقيع
Trusted TSA|TSA de confiance|TSA de confianza|受信任的 TSA|信頼済み TSA|TSA confiável|TSA موثوق
TSA trust could not be verified|Confiance de la TSA non vérifiable|No se pudo verificar la confianza de la TSA|无法验证 TSA 信任|TSA の信頼を検証できませんでした|Não foi possível verificar a confiança da TSA|تعذر التحقق من ثقة TSA
Preflight and accessibility report|Rapport de contrôle et d’accessibilité|Informe de comprobación y accesibilidad|预检与无障碍报告|事前チェックおよびアクセシビリティレポート|Relatório de verificação e acessibilidade|تقرير الفحص وإمكانية الوصول
Document sidebar|Panneau latéral du document|Panel lateral del documento|文档侧边栏|文書サイドバー|Painel lateral do documento|الشريط الجانبي للمستند
Page thumbnails|Vignettes des pages|Miniaturas de páginas|页面缩略图|ページサムネイル|Miniaturas das páginas|صور مصغرة للصفحات
Comments and notes|Commentaires et notes|Comentarios y notas|评论与批注|コメントとメモ|Comentários e notas|التعليقات والملاحظات
PDF document view|Vue du document PDF|Vista del documento PDF|PDF 文档视图|PDF 文書ビュー|Visualização do documento PDF|عرض مستند PDF
No selectable text found on this page.|Aucun texte sélectionnable trouvé sur cette page.|No se encontró texto seleccionable en esta página.|此页面上未找到可选择的文本。|このページには選択可能なテキストがありません。|Nenhum texto selecionável encontrado nesta página.|لم يُعثر على نص قابل للتحديد في هذه الصفحة.
File not found or inaccessible.|Fichier introuvable ou inaccessible.|Archivo no encontrado o inaccesible.|文件未找到或无法访问。|ファイルが見つからないかアクセスできません。|Arquivo não encontrado ou inacessível.|الملف غير موجود أو تعذر الوصول إليه.
Enter document password:|Saisissez le mot de passe du document :|Introduzca la contraseña del documento:|请输入文档密码：|文書のパスワードを入力してください:|Digite a senha do documento:|أدخل كلمة مرور المستند:
Incorrect password. Please try again or click Cancel:|Mot de passe incorrect. Réessayez ou cliquez sur Annuler :|Contraseña incorrecta. Inténtelo de nuevo o pulse Cancelar:|密码错误。请重试或点击取消：|パスワードが違います。再試行するかキャンセルを押してください:|Senha incorreta. Tente novamente ou clique em Cancelar:|كلمة المرور غير صحيحة. أعد المحاولة أو اضغط إلغاء:
Incorrect PDF password; please try again.|Mot de passe PDF incorrect ; veuillez réessayer.|Contraseña PDF incorrecta; inténtelo de nuevo.|PDF 密码错误，请重试。|PDF のパスワードが違います。再試行してください。|Senha do PDF incorreta; tente novamente.|كلمة مرور PDF غير صحيحة؛ يرجى المحاولة مرة أخرى.
Password was entered incorrectly too many times. Could not open file.|Mot de passe incorrect saisi trop de fois. Impossible d’ouvrir le fichier.|Se introdujo una contraseña incorrecta demasiadas veces. No se pudo abrir el archivo.|密码输入错误次数过多，无法打开文件。|パスワードの誤入力が多すぎるため、ファイルを開けませんでした。|Senha incorreta digitada muitas vezes. Não foi possível abrir o arquivo.|تم إدخال كلمة مرور غير صحيحة مرات عديدة. تعذر فتح الملف.
Failed|Échec|Falló|失败|失敗|Falhou|فشل
PDF note|Note PDF|Nota PDF|PDF 批注|PDF メモ|Nota PDF|ملاحظة PDF
Form filling|Remplissage de formulaire|Relleno de formulario|表单填写|フォーム入力|Preenchimento de formulário|تعبئة النموذج
Password cannot be empty.|Le mot de passe ne peut pas être vide.|La contraseña no puede estar vacía.|密码不能为空。|パスワードは空にできません。|A senha não pode ficar vazia.|لا يمكن أن تكون كلمة المرور فارغة.
Note cannot be empty.|La note ne peut pas être vide.|La nota no puede estar vacía.|批注不能为空。|メモは空にできません。|A nota não pode ficar vazia.|لا يمكن أن تكون الملاحظة فارغة.
Cannot overwrite source PDF.|Impossible d’écraser le PDF source.|No se puede sobrescribir el PDF de origen.|无法覆盖源 PDF。|元の PDF を上書きできません。|Não é possível sobrescrever o PDF de origem.|لا يمكن الكتابة فوق ملف PDF الأصلي.
Do not overwrite the source PDF. Choose a different output name.|N’écrasez pas le PDF source. Choisissez un autre nom de sortie.|No sobrescriba el PDF de origen. Elija un nombre de salida distinto.|请勿覆盖源 PDF，请选择其他输出名称。|元の PDF を上書きしないでください。別の出力名を選択してください。|Não sobrescreva o PDF de origem. Escolha outro nome de saída.|لا تكتب فوق ملف PDF الأصلي. اختر اسم إخراج مختلفاً.
full page|page entière|página completa|整页|ページ全体|página inteira|الصفحة كاملة
chars|car.|car.|字符|文字|caract.|حرف
selected|sélectionné(s)|seleccionado(s)|已选择|選択済み|selecionado(s)|محدد
Ctrl+C copy • Esc clear|Ctrl+C copier • Échap effacer|Ctrl+C copiar • Esc limpiar|Ctrl+C 复制 • Esc 清除|Ctrl+C コピー • Esc クリア|Ctrl+C copiar • Esc limpar|Ctrl+C نسخ • Esc مسح
min|min|min|分钟|分|min|دقيقة
Encrypted|Chiffré|Cifrado|已加密|暗号化済み|Criptografado|مشفر
Local|Local|Local|本地|ローカル|Local|محلي
Reading mode|Mode de lecture|Modo de lectura|阅读模式|閲覧モード|Modo de leitura|وضع القراءة
Normal|Normal|Normal|标准|標準|Normal|عادي
Sepia|Sépia|Sepia|护眼棕|セピア|Sépia|سيبيا
Search result count|Nombre de résultats|Número de resultados|搜索结果数|検索結果数|Contagem de resultados|عدد نتائج البحث
Searching…|Recherche en cours…|Buscando…|正在搜索…|検索中…|Pesquisando…|جارٍ البحث…
Match|Correspondance|Coincidencia|匹配|一致|Correspondência|تطابق
no results found|aucun résultat trouvé|no se encontraron resultados|未找到结果|結果が見つかりません|nenhum resultado encontrado|لم يتم العثور على نتائج
This PDF appears to be scanned (no text layer); OCR is recommended for searching.|Ce PDF semble numérisé (sans couche de texte) ; l’OCR est recommandé pour rechercher.|Este PDF parece estar escaneado (sin capa de texto); se recomienda OCR para buscar.|此 PDF 似乎是扫描件（无文本层）；建议执行 OCR 以便搜索。|この PDF はスキャン文書のようです（テキスト層なし）。検索には OCR を推奨します。|Este PDF parece digitalizado (sem camada de texto); recomenda-se OCR para pesquisar.|يبدو أن ملف PDF هذا ممسوح ضوئياً (بدون طبقة نص)؛ يُنصح باستخدام OCR للبحث.
pages have no text layer (OCR may be needed).|pages n’ont pas de couche de texte (OCR éventuellement nécessaire).|páginas no tienen capa de texto (puede necesitarse OCR).|页无文本层（可能需要 OCR）。|ページにテキスト層がありません（OCR が必要な場合があります）。|páginas não têm camada de texto (OCR pode ser necessário).|صفحات بدون طبقة نص (قد يلزم OCR).
scanned pages skipped|pages numérisées ignorées|páginas escaneadas omitidas|已跳过扫描页|スキャンページをスキップ|páginas digitalizadas ignoradas|تم تخطي الصفحات الممسوحة
Loading thumbnails|Chargement des vignettes|Cargando miniaturas|正在加载缩略图|サムネイルを読み込み中|Carregando miniaturas|جارٍ تحميل الصور المصغرة
Deskew, cleanup, and column reading order (recommended)|Redressement, nettoyage et ordre de lecture des colonnes (recommandé)|Enderezar, limpiar y orden de lectura por columnas (recomendado)|纠偏、清理和分栏阅读顺序（推荐）|傾き補正・ノイズ除去・段組み読み順（推奨）|Correção de inclinação, limpeza e ordem de colunas (recomendado)|تصحيح الميل والتنظيف وترتيب قراءة الأعمدة (موصى به)
The new text did not fit without overlapping content below or table borders. Choose shorter text or a smaller font size.|Le nouveau texte ne tient pas sans chevaucher le contenu ci-dessous ou les bordures du tableau. Choisissez un texte plus court ou une taille de police plus petite.|El nuevo texto no cabe sin superponerse al contenido inferior o los bordes de la tabla. Elija un texto más corto o un tamaño de fuente menor.|新文本无法在不覆盖下方内容或表格边框的情况下容纳。请选择更短的文本或更小的字号。|新しいテキストは下の内容や表の罫線と重ならずに収まりませんでした。短いテキストか小さいフォントサイズを選んでください。|O novo texto não coube sem sobrepor o conteúdo abaixo ou as bordas da tabela. Escolha um texto mais curto ou um tamanho de fonte menor.|لم يتسع النص الجديد دون التداخل مع المحتوى أدناه أو حدود الجدول. اختر نصاً أقصر أو حجم خط أصغر.
The new text did not fit without colliding with adjacent text on the right. Try shorter text.|Le nouveau texte ne tient pas sans chevaucher le texte adjacent à droite. Essayez un texte plus court.|El nuevo texto no cabe sin chocar con el texto adyacente a la derecha. Pruebe un texto más corto.|新文本无法在不与右侧相邻文本重叠的情况下容纳。请尝试更短的文本。|新しいテキストは右側の隣接テキストと重ならずに収まりませんでした。短いテキストを試してください。|O novo texto não coube sem colidir com o texto adjacente à direita. Tente um texto mais curto.|لم يتسع النص الجديد دون الاصطدام بالنص المجاور على اليمين. جرّب نصاً أقصر.
Open / Unset|Ouvert / Non défini|Abierto / Sin definir|打开 / 未设置|未設定 / オープン|Aberto / Não definido|مفتوح / غير محدد
Accepted|Accepté|Aceptado|已接受|承認済み|Aceito|مقبول
Rejected|Rejeté|Rechazado|已拒绝|却下|Rejeitado|مرفوض
Cancelled|Annulé|Cancelado|已取消|キャンセル|Cancelado|ملغى
Review Status|Statut de révision|Estado de revisión|审阅状态|レビュー状態|Status da revisão|حالة المراجعة
Save Status|Enregistrer le statut|Guardar estado|保存状态|状態を保存|Salvar status|حفظ الحالة
Reply…|Répondre…|Responder…|回复…|返信…|Responder…|رد…
Add Reply|Ajouter une réponse|Añadir respuesta|添加回复|返信を追加|Adicionar resposta|إضافة رد
Replies|Réponses|Respuestas|回复|返信|Respostas|الردود
Write a reply…|Écrire une réponse…|Escribir una respuesta…|输入回复…|返信を入力…|Escreva uma resposta…|اكتب رداً…
Revision History|Historique des révisions|Historial de revisiones|修订历史|改訂履歴|Histórico de revisões|سجل المراجعات
Merge…|Fusionner…|Combinar…|合并…|結合…|Mesclar…|دمج…
Merge Comments from Another PDF…|Fusionner les commentaires d’un autre PDF…|Combinar comentarios de otro PDF…|从另一个 PDF 合并批注…|別の PDF からコメントを結合…|Mesclar comentários de outro PDF…|دمج التعليقات من ملف PDF آخر…
Conflict Detected|Conflit détecté|Conflicto detectado|检测到冲突|競合を検出|Conflito detectado|تم اكتشاف تعارض
Comment reply|Réponse au commentaire|Respuesta al comentario|批注回复|コメント返信|Resposta ao comentário|رد على التعليق
Comment status update|Mise à jour du statut du commentaire|Actualización de estado del comentario|批注状态更新|コメント状態更新|Atualização de status do comentário|تحديث حالة التعليق
Merge comments|Fusionner les commentaires|Combinar comentarios|合并批注|コメントを結合|Mesclar comentários|دمج التعليقات
Save as new copy|Enregistrer comme nouvelle copie|Guardar como nueva copia|另存为新副本|新しいコピーとして保存|Salvar como nova cópia|حفظ كنسخة جديدة
Backup and overwrite|Sauvegarder et écraser|Hacer copia de seguridad y sobrescribir|备份并覆盖|バックアップして上書き|Fazer backup e sobrescrever|نسخ احتياطي واستبدال
This PDF was modified on disk by another process after it was opened.|Ce PDF a été modifié sur le disque par un autre processus après son ouverture.|Este PDF fue modificado en el disco por otro proceso después de abrirlo.|此 PDF 在打开后已被其他进程在磁盘上修改。|この PDF は開いた後に別のプロセスによってディスク上で変更されました。|Este PDF foi modificado no disco por outro processo após ser aberto.|تم تعديل ملف PDF هذا على القرص بواسطة عملية أخرى بعد فتحه.
This PDF was modified on disk by another process after it was opened. Saving as a new copy is recommended to preserve the other user's changes.|Ce PDF a été modifié sur le disque par un autre processus après son ouverture. Il est recommandé d’enregistrer sous forme de nouvelle copie pour préserver les modifications de l’autre utilisateur.|Este PDF fue modificado en el disco por otro proceso después de abrirlo. Se recomienda guardar como nueva copia para conservar los cambios del otro usuario.|此 PDF 在打开后已被其他进程在磁盘上修改。建议另存为新副本以保留其他用户的更改。|この PDF は開いた後に別のプロセスによってディスク上で変更されました。他のユーザーの変更を保護するため、新しいコピーとして保存することをお勧めします。|Este PDF foi modificado no disco por outro processo após ser aberto. Recomenda-se salvar como nova cópia para preservar as alterações do outro usuário.|تم تعديل ملف PDF هذا على القرص بواسطة عملية أخرى بعد فتحه. يُنصح بالحفظ كنسخة جديدة للحفاظ على تغييرات المستخدم الآخر.
Select a different source PDF.|Sélectionnez un autre PDF source.|Seleccione otro PDF de origen.|请选择其他源 PDF。|別の元 PDF を選択してください。|Selecione outro PDF de origem.|حدد ملف PDF مصدر آخر.
Data Processing: 100% Local / Offline (no data leaves this device)|Traitement des données : 100 % local / hors ligne (aucune donnée ne quitte cet appareil)|Procesamiento de datos: 100 % local / sin conexión (ningún dato sale del dispositivo)|数据处理：100% 本地/离线（数据不离开此设备）|データ処理：100% ローカル / オフライン（データはデバイス外へ送信されません）|Processamento de dados: 100% local / offline (nenhum dado sai deste dispositivo)|معالجة البيانات: محلي / دون اتصال 100% (لا تغادر أي بيانات هذا الجهاز)
Decision-support output; verify the answer against the cited page.|Résultat d’aide à la décision ; vérifiez la réponse sur la page citée.|Salida de apoyo a la decisión; verifique la respuesta en la página citada.|决策支持输出；请在引用页面上核实答案。|意思決定支援出力です。引用ページで回答を確認してください。|Saída de apoio à decisão; verifique a resposta na página citada.|مخرج لدعم القرار؛ تحقق من الإجابة في الصفحة المقتبس منها.
Data Processing: Crossref (Online DOI)|Traitement des données : Crossref (DOI en ligne)|Procesamiento de datos: Crossref (DOI en línea)|数据处理：Crossref（在线 DOI）|データ処理：Crossref（オンライン DOI）|Processamento de dados: Crossref (DOI online)|معالجة البيانات: Crossref (DOI عبر الإنترنت)
Data Processing: Local PDF (Offline)|Traitement des données : PDF local (hors ligne)|Procesamiento de datos: PDF local (sin conexión)|数据处理：本地 PDF（离线）|データ処理：ローカル PDF（オフライン）|Processamento de dados: PDF local (offline)|معالجة البيانات: PDF محلي (دون اتصال)
Copy Table (TSV)|Copier le tableau (TSV)|Copiar tabla (TSV)|复制表格 (TSV)|表をコピー (TSV)|Copiar tabela (TSV)|نسخ الجدول (TSV)
Table copied to clipboard (TSV)|Tableau copié dans le presse-papiers (TSV)|Tabla copiada al portapapeles (TSV)|表格已复制到剪贴板 (TSV)|表をクリップボードにコピーしました (TSV)|Tabela copiada para a área de transferência (TSV)|تم نسخ الجدول إلى الحافظة (TSV)
100% Local / Offline|100 % local / hors ligne|100 % local / sin conexión|100% 本地/离线|100% ローカル / オフライン|100% local / offline|محلي / دون اتصال 100%
tables found|tableaux trouvés|tablas encontradas|个表格|件の表を検出|tabelas encontradas|جداول تم العثور عليها
Price: Free (0 TL) — no subscription, ads, or hidden fees.|Prix : gratuit (0 TL) — sans abonnement, publicité ni frais cachés.|Precio: Gratis (0 TL) — sin suscripción, anuncios ni cargos ocultos.|价格：免费 (0 TL) — 无订阅、无广告、无隐藏费用。|価格：無料 (0 TL) — サブスクリプション・広告・隠れた費用はありません。|Preço: Gratuito (0 TL) — sem assinatura, anúncios ou taxas ocultas.|السعر: مجاني (0 TL) — بدون اشتراك أو إعلانات أو رسوم مخفية.
License: GNU AGPL-3.0-or-later — inspect, modify, and redistribute under the same license; provided without warranty.|Licence : GNU AGPL-3.0-or-later — consulter, modifier et redistribuer sous la même licence ; sans garantie.|Licencia: GNU AGPL-3.0-or-later — inspeccionar, modificar y redistribuir bajo la misma licencia; sin garantía.|许可证：GNU AGPL-3.0-or-later — 可在相同许可证下查看、修改和再分发；不提供担保。|ライセンス：GNU AGPL-3.0-or-later — 同一ライセンス下で閲覧・改変・再配布可能（無保証）。|Licença: GNU AGPL-3.0-or-later — inspecione, modifique e redistribua sob a mesma licença; sem garantia.|الترخيص: GNU AGPL-3.0-or-later — يمكنك الفحص والتعديل وإعادة التوزيع بموجب نفس الترخيص؛ بدون ضمان.
Data Processing: Core PDF, OCR, table, citation, and AI summary tools run 100% locally; online tools send data only with your explicit consent.|Traitement des données : les outils PDF, OCR, tableaux, citations et résumé IA fonctionnent en local ; les outils en ligne n’envoient des données qu’avec votre accord explicite.|Procesamiento de datos: PDF, OCR, tablas, citas y resumen IA funcionan localmente; las herramientas en línea solo envían datos con su consentimiento explícito.|数据处理：核心 PDF、OCR、表格、引用和 AI 摘要工具均在本地运行；在线工具仅在您明确同意后发送数据。|データ処理：基本 PDF・OCR・表・引用・AI 要約はすべてローカルで動作し、オンライン機能は明示的な同意がある場合のみ送信します。|Processamento de dados: PDF, OCR, tabelas, citações e resumo IA funcionam localmente; ferramentas online só enviam dados com consentimento explícito.|معالجة البيانات: تعمل أدوات PDF وOCR والجداول والاقتباس وملخص الذكاء الاصطناعي محلياً؛ ولا ترسل الأدوات عبر الإنترنت البيانات إلا بموافقتك الصريحة.
Full version active — no additional payment or subscription required.|Version complète active — aucun paiement supplémentaire ni abonnement requis.|Versión completa activa — no se requiere pago adicional ni suscripción.|完整版已激活 — 无需额外付款或订阅。|フルバージョンが有効です — 追加の支払いやサブスクリプションは不要です。|Versão completa ativa — nenhum pagamento adicional ou assinatura necessária.|النسخة الكاملة نشطة — لا يلزم دفع إضافي أو اشتراك.
Crash recovery copy detected|Copie de récupération après plantage détectée|Copia de recuperación tras fallo detectada|检测到崩溃恢复副本|クラッシュ復旧用コピーを検出しました|Cópia de recuperação após falha detectada|تم اكتشاف نسخة استرداد بعد التعطل
A verified recovery copy was found for this unreadable PDF. Open the recovery copy in a new tab? (Source file will not be modified)|Une copie de récupération vérifiée a été trouvée pour ce PDF illisible. Ouvrir la copie dans un nouvel onglet ? (Le fichier source ne sera pas modifié)|Se encontró una copia de recuperación verificada para este PDF ilegible. ¿Abrir la copia en una nueva pestaña? (El archivo original no se modificará)|发现此无法读取的 PDF 的已验证恢复副本。是否在新标签页中打开该副本？（源文件不会被修改）|この読み取れない PDF の検証済み復旧コピーが見つかりました。新しいタブで開きますか？（元のファイルは変更されません）|Foi encontrada uma cópia de recuperação verificada para este PDF ilegível. Abrir a cópia em uma nova aba? (O arquivo de origem não será modificado)|تم العثور على نسخة استرداد موثوقة لملف PDF غير القابل للقراءة هذا. هل تريد فتح نسخة الاسترداد في علامة تبويب جديدة؟ (لن يتم تعديل الملف الأصلي)
Discard|Ignorer|Descartar|放弃|破棄|Descartar|تجاهل
Confirm page deletion|Confirmer la suppression de pages|Confirmar eliminación de páginas|确认删除页面|ページ削除の確認|Confirmar exclusão de páginas|تأكيد حذف الصفحات
Pages to delete|Pages à supprimer|Páginas para eliminar|要删除的页面|削除するページ|Páginas a excluir|الصفحات المراد حذفها
Impact|Impact|Impacto|影响|影響|Impacto|التأثير
Unsaved changes|Modifications non enregistrées|Cambios sin guardar|未保存的更改|未保存の変更|Alterações não salvas|تغييرات غير محفوظة
Add Text Studio|Studio d’ajout de texte|Estudio de texto|添加文本工作室|テキスト追加スタジオ|Estúdio de Texto|استوديو إضافة النص
Transparent background (does not cover content below)|Arrière-plan transparent (ne masque pas le contenu)|Fondo transparente (no oculta el contenido)|透明背景（不遮挡下方内容）|透明背景（下の内容を隠さない）|Fundo transparente (não cobre o conteúdo)|خلفية شفافة (لا تغطي المحتوى أسفلها)
Light tint background|Arrière-plan légèrement teinté|Fondo ligeramente sombreado|浅色底纹背景|薄い色付き背景|Fundo levemente colorido|خلفية ملونة خفيفة
Existing text boxes|Zones de texte existantes|Cuadros de texto existentes|现有文本框|既存のテキストボックス|Caixas de texto existentes|مربعات النص الموجودة
Add New|Ajouter|Añadir nuevo|新增|新規追加|Adicionar novo|إضافة جديد
Update Selected|Mettre à jour|Actualizar seleccionado|更新所选|選択項目を更新|Atualizar selecionado|تحديث المحدد
Delete Selected|Supprimer la sélection|Eliminar seleccionado|删除所选|選択項目を削除|Excluir selecionado|حذف المحدد
Font size|Taille de police|Tamaño de fuente|字号|フォントサイズ|Tamanho da fonte|حجم الخط
Text color|Couleur du texte|Color del texto|文本颜色|文字色|Cor do texto|لون النص
Position and Size|Position et taille|Posición y tamaño|位置和大小|位置とサイズ|Posição e tamanho|الموضع والحجم
Digital signature warning|Avertissement de signature numérique|Advertencia de firma digital|数字签名警告|デジタル署名の警告|Aviso de assinatura digital|تحذير التوقيع الرقمي
Modifying this document will invalidate existing digital signatures|Modifier ce document invalidera les signatures numériques existantes|Modificar este documento invalidará las firmas digitales existentes|修改此文档将使现有数字签名失效|この文書を変更すると既存のデジタル署名は無効になります|Modificar este documento invalidará as assinaturas digitais existentes|تعديل هذا المستند سيبطل التوقيعات الرقمية الموجودة
Signed document was modified — digital signature is invalid!|Le document signé a été modifié — la signature numérique est invalide !|El documento firmado fue modificado — ¡la firma digital no es válida!|已签名文档被修改 — 数字签名无效！|署名済み文書が変更されました — デジタル署名は無効です！|O documento assinado foi modificado — a assinatura digital é inválida!|تم تعديل المستند الموقع — التوقيع الرقمي غير صالح!
More|Plus|Más|更多|その他|Mais|المزيد
More tools|Plus d’outils|Más herramientas|更多工具|その他のツール|Mais ferramentas|المزيد من الأدوات
OCR Confidence Score|Score de confiance OCR|Puntuación de confianza OCR|OCR 置信度评分|OCR 信頼スコア|Pontuação de confiança OCR|درجة ثقة OCR
Manual Correction|Correction manuelle|Corrección manual|手动修正|手動修正|Correção manual|تصحيح يدوي
Save Correction…|Enregistrer la correction…|Guardar corrección…|保存修正…|修正を保存…|Salvar correção…|حفظ التصحيح…
Average OCR confidence|Confiance OCR moyenne|Confianza media de OCR|平均 OCR 置信度|平均 OCR 信頼度|Confiança média de OCR|متوسط ثقة OCR
Low-confidence pages|Pages à faible confiance|Páginas de baja confianza|低置信度页面|低信頼度ページ|Páginas de baixa confiança|الصفحات ذات الثقة المنخفضة
"""
for row in ROWS.strip().splitlines():
    parts = row.split("|")
    if len(parts) != 7:
        raise ValueError("Invalid translation row")
    for code, value in zip(CODES, parts[1:]):
        CATALOGS[code][parts[0]] = value


_TEMPLATE_PATTERNS = tuple(
    (re.compile("^" + re.escape(template).replace(re.escape("{n}"), r"(\d+)") + "$"), template)
    for template in (
        "Page {n}",
        "{n} tools",
        "{n} topics",
        "All pages ({n})",
        "Current page ({n})",
        "{n} page(s) will be printed.",
    )
)
_PRINT_PAGE_PAIR_RE = re.compile(r"^Page (\d+) \((\d+) / (\d+)\)$")


def translate_english(text, code):
    if not isinstance(text, str) or not text:
        return text
    catalog = CATALOGS.get(code)
    if not catalog:
        return text
    if text in catalog:
        return catalog[text]
    if text.startswith("Print — "):
        return catalog.get("Print", "Print") + " — " + text[len("Print — "):]
    pair = _PRINT_PAGE_PAIR_RE.fullmatch(text)
    if pair and "Page {n}" in catalog:
        return f"{catalog['Page {n}'].format(n=pair.group(1))} ({pair.group(2)} / {pair.group(3)})"
    for pattern, template in _TEMPLATE_PATTERNS:
        match = pattern.fullmatch(text)
        if match and template in catalog:
            return catalog[template].format(n=match[1])
    if text.endswith("…") and text[:-1] in catalog:
        return catalog[text[:-1]] + "…"
    if text.isupper() and text.title() in catalog:
        return catalog[text.title()].upper()
    if " • " in text:
        return " • ".join(translate_english(part, code) for part in text.split(" • "))
    return text


for _code, _label in zip(CODES, (
    "Lire à voix haute à partir d’ici", "Leer en voz alta desde aquí",
    "从此处朗读", "ここから読み上げる", "Ler em voz alta a partir daqui", "القراءة بصوت عالٍ من هنا")):
    CATALOGS[_code]["Read aloud from here"] = _label
